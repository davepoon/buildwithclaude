# DIYPets

Desktop pets for Claude Code with a local MCP server and an SVG mascot creation skill.

## Prerequisites

Install DIYPets and ensure `diypets` is on PATH. Restart Claude Code after changing PATH.

Windows x64:

```powershell
winget install --id smresponsibilities.diypets --exact
```

macOS Apple Silicon / Linux x64:

```bash
brew install smresponsibilities/tap/diypets
```

Other installation options: [GitHub releases](https://github.com/smresponsibilities/diypets/releases/latest) and [source instructions](https://github.com/smresponsibilities/diypets#install).

## Usage

The plugin connects to `diypets mcp` over stdio. Start the desktop app using `diypets` or the `launch_app` tool. The bridge can list tools without a display, but desktop reactions need the app running.

Example prompts:

- Show a speech bubble saying "Build passed".
- Drop a toy ball for the pets.
- Create a custom mascot from an SVG.

The bundled `diypets-creator` skill describes the supported SVG format. Lifecycle hooks are optional and are not installed by this plugin.

[Project source](https://github.com/smresponsibilities/diypets) · [Live sandbox](https://shivammahajan.com/diypets/)

License: MIT OR Apache-2.0.

---
name: kernelgen-flagos
category: ai-ml
description: "Generate, optimize, and specialize GPU Triton kernels for FlagGems, vLLM, or general Python/Triton repositories via the KernelGen MCP service. Use when the user asks to create a GPU kernel operator, optimize Triton kernel performance, or migrate operators to target accelerator platforms."
license: Apache-2.0
---

# kernelgen-flagos

Unified entry point for GPU/Triton operator generation, iterative optimization, and platform specialization from FlagOS. This skill routes requests to specialized sub-skill guides and requires the remote `kernelgen-server` MCP service; it never substitutes hand-written Triton code when MCP is unavailable.

Upstream source: [flagos-ai/skills](https://github.com/flagos-ai/skills) (`skills/kernelgen-flagos`, Apache-2.0), pinned at commit `2ffcb67203d502c864f4e5191e75f936f4dabaa1`.

## When to Use This Skill

- Generate a new GPU/Triton kernel operator (e.g. "generate an operator for relu", "create a Triton kernel for rms_norm").
- Optimize or speed up an existing Triton kernel ("optimize triton kernel", "speed up this operator").
- Specialize or migrate a Triton operator to another accelerator platform such as Ascend NPU ("specialize operator", "migrate to Ascend").
- Work inside a FlagGems or vLLM repository and want repo-specific operator integration (FlagGems built-in/external/experimental modes, vLLM CustomOp registration).
- Submit feedback or a bug report about KernelGen operator generation.

## What This Skill Does

1. **Checks MCP readiness first.** Verifies that a KernelGen MCP server is configured and reachable before any generation or optimization step. If it is missing or unreachable, it stops and guides setup instead of writing Triton kernels manually.
2. **Detects the target repository type.** Inspects `pyproject.toml` / `setup.py` / `setup.cfg` and directory markers such as `src/flag_gems/` or `vllm/` with `csrc/` to classify the repo as FlagGems, vLLM, or general Python/Triton (unless the user explicitly specifies a workflow).
3. **Dispatches to the matching upstream sub-skill guide.** Loads the full `kernelgen-*.md` guide for the detected repo and task type from the skill directory and follows its workflow to completion.
4. **Routes all code generation through KernelGen MCP tools.** Calls the connected KernelGen MCP tools (`generate_kernel`, `optimize_kernel`, and `specialize_kernel`; upstream references them as `mcp__kernelgen-mcp__generate_kernel` and peers, while tool prefixes follow your configured MCP server key).
5. **Handles feedback requests.** Uses `kernelgen-submit-feedback.md` for bug reports and feedback, then asks whether to resume the operator workflow.

## How to Use

### Basic Usage

**Prerequisites:**

1. Obtain a KernelGen user Token by registering at <https://kernelgen.flagos.io/mcp>. Never hardcode the Token into skill files or commit it to version control.
2. Configure the KernelGen MCP server in project `.mcp.json` (or your client's MCP settings). The default endpoint is SSE at `https://kernelgen.flagos.io/sse/`; the service URL is built-in and only the Token is user-supplied:

```json
{
  "mcpServers": {
    "kernelgen-server": {
      "type": "sse",
      "url": "https://kernelgen.flagos.io/sse/",
      "headers": {
        "Authorization": "Bearer <YOUR_KERNELGEN_TOKEN>"
      }
    }
  }
}
```

3. Restart Claude Code after writing MCP configuration so the `kernelgen-server` tools are loaded, then reconnect/verify they are available.

**Fetch the full sub-skill guides (required for local dispatch):**

This directory listing contains only `SKILL.md`, while upstream's full workflow lives in 10 sibling markdown guides in the same directory. Download them from the pinned upstream commit into this skill's folder (`<skill_dir>` = the directory containing this `SKILL.md`):

- `kernelgen-generate.md`
- `kernelgen-generate-for-flaggems.md`
- `kernelgen-generate-for-vllm.md`
- `kernelgen-optimize.md`
- `kernelgen-optimize-for-flaggems.md`
- `kernelgen-optimize-for-vllm.md`
- `kernelgen-specialize.md`
- `kernelgen-specialize-for-flaggems.md`
- `kernelgen-mcp-setup.md`
- `kernelgen-submit-feedback.md`

Using Python (run with `<skill_dir>` set to this skill's directory):

```bash
python - <<'EOF'
import urllib.request, pathlib
base = "https://raw.githubusercontent.com/flagos-ai/skills/2ffcb67203d502c864f4e5191e75f936f4dabaa1/skills/kernelgen-flagos"
files = ["kernelgen-generate.md", "kernelgen-generate-for-flaggems.md", "kernelgen-generate-for-vllm.md", "kernelgen-optimize.md", "kernelgen-optimize-for-flaggems.md", "kernelgen-optimize-for-vllm.md", "kernelgen-specialize.md", "kernelgen-specialize-for-flaggems.md", "kernelgen-mcp-setup.md", "kernelgen-submit-feedback.md"]
out = pathlib.Path("<skill_dir>")
for name in files:
    (out / name).write_bytes(urllib.request.urlopen(f"{base}/{name}", timeout=60).read())
EOF
```

You can also review or download all files directly from the pinned tree: https://github.com/flagos-ai/skills/tree/2ffcb67203d502c864f4e5191e75f936f4dabaa1/skills/kernelgen-flagos.

**Example prompts:**

```
Generate a relu operator for this repository
/kernelgen-flagos rms_norm --func-type normalization
Optimize this Triton kernel and integrate it into FlagGems
Specialize this Triton operator for Ascend NPU
Report a bug with the kernel generated for my custom op
```

## Example

**User**: "Generate a rms_norm operator for my FlagGems checkout."

**Output** (illustrative workflow trace; actual kernel code and test results come from live KernelGen MCP calls):

```text
1. MCP check: found kernelgen MCP server in .mcp.json; tools reachable.
2. Repo detection: pyproject.toml name = "flag_gems" and src/flag_gems/ present -> FlagGems.
3. Dispatch: read kernelgen-generate-for-flaggems.md from this skill directory.
4. Generation: called KernelGen MCP generate_kernel for rms_norm and reviewed returned operator + wrapper files.
5. Integration: wrote files to the FlagGems path specified by the guide and reported the guide's verification commands to run locally.
```

## Tips

- **MCP is mandatory:** if KernelGen MCP is unconfigured, unreachable, or still failing after the guide's retries, stop and report the issue. Do not fall back to writing Triton kernels or PyTorch wrappers by hand.
- **Tool name prefix:** upstream guides reference `mcp__kernelgen-mcp__*`; if your MCP config key is `kernelgen-server`, call the matching `generate_kernel` / `optimize_kernel` / `specialize_kernel` tools under your host's actual prefix for that connected server.
- **Respect user overrides:** if the user explicitly names FlagGems, vLLM, or general mode, honor it instead of auto-detection.
- **Read one guide fully:** always read the entire dispatched `kernelgen-*.md` file before executing, and do not mix steps from different sub-skill guides.
- **Review before merging optimizations:** inspect generated diffs with `git diff` and run the repository's own tests/benchmarks on your target hardware before accepting performance claims.

---

Apache-2.0 licensed. Prepared from upstream FlagOS Skills (`flagos-ai/skills`) with attribution preserved.

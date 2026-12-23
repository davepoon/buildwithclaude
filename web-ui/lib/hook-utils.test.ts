import { describe, it } from 'node:test'
import assert from 'node:assert/strict'
import { generateHookConfig } from './hook-utils.ts'
import type { Hook } from './hooks-types'

const BASH_BODY = `file_path=$(jq -r '.tool_input.file_path // empty')
patterns=('.env' '.git/')
for pattern in "\${patterns[@]}"; do
  [[ "$file_path" == *"$pattern"* ]] && exit 2
done
exit 0`

function exportedScript(script: string, language: string) {
  const hook: Hook = {
    slug: 'demo',
    name: 'demo',
    description: '',
    category: 'security',
    event: 'PreToolUse',
    matcher: 'Edit',
    language,
    content: `### Script\n\n\`\`\`${language}\n${script}\n\`\`\`\n`,
  }
  return generateHookConfig(hook).scriptContent
}

describe('generateHookConfig', () => {
  it('adds a bash shebang to exported bash scripts without one', () => {
    assert.equal(exportedScript(BASH_BODY, 'bash'), `#!/bin/bash\n${BASH_BODY}`)
  })

  it('keeps an existing shebang and leaves non-bash scripts unchanged', () => {
    const withEnvBash = `#!/usr/bin/env bash\n${BASH_BODY}`
    assert.equal(exportedScript(withEnvBash, 'bash'), withEnvBash)

    const python = 'import json\nimport sys\ndata = json.load(sys.stdin)\nprint(data)'
    assert.equal(exportedScript(python, 'python'), python)
  })
})

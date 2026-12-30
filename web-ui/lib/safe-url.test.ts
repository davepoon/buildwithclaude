import { it } from 'node:test'
import assert from 'node:assert/strict'
import { httpUrl, pluginRepositoryUrl } from './safe-url.ts'

it('keeps http(s) URLs and drops every other scheme', () => {
  assert.equal(httpUrl(' https://github.com/a/b '), 'https://github.com/a/b')
  for (const bad of ['javascript:alert(1)', ' JavaScript:alert(1)//https://x', 'data:text/html,x', 'a/b', '', null, undefined])
    assert.equal(httpUrl(bad), undefined)
})

it('opens the pinned plugin folder instead of the monorepo root', () => {
  const root = 'https://github.com/example/tools'
  const sha = 'a'.repeat(40)
  const source = { source: 'git-subdir', url: root + '.git', sha, path: 'plugins/report-tools' }
  assert.equal(pluginRepositoryUrl(root, source), `${root}/tree/${sha}/plugins/report-tools`)
  assert.equal(pluginRepositoryUrl(root, { ...source, ref: 'main' }), `${root}/tree/${sha}/plugins/report-tools`)

  for (const other of [
    './plugins/report-tools', null, { ...source, source: 'url' },
    { ...source, url: 'https://github.com/example/other.git' },
    { ...source, sha: undefined, ref: 'main' }, { ...source, sha: sha.slice(0, 7) },
    { ...source, path: '../outside' }, { ...source, path: 'plugins//tools' },
    { ...source, path: '/plugins' }, { ...source, path: 'plugins/a#readme' },
  ]) assert.equal(pluginRepositoryUrl(root, other), root)

  assert.equal(pluginRepositoryUrl('https://example.org/tools', source), 'https://example.org/tools')
  assert.equal(pluginRepositoryUrl(undefined, source), undefined)
  assert.equal(pluginRepositoryUrl('file:///tmp/tools', source), undefined)
})

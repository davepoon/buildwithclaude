import { it } from 'node:test'
import assert from 'node:assert/strict'
import { httpUrl } from './safe-url.ts'

it('keeps http(s) URLs and drops every other scheme', () => {
  assert.equal(httpUrl(' https://github.com/a/b '), 'https://github.com/a/b')
  for (const bad of ['javascript:alert(1)', ' JavaScript:alert(1)//https://x', 'data:text/html,x', 'a/b', '', null, undefined])
    assert.equal(httpUrl(bad), undefined)
})

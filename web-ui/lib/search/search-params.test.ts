import { describe, it } from 'node:test'
import assert from 'node:assert/strict'
import { buildSearchFilter, buildSearchSort } from './search-params.ts'

describe('search filter and sort contract', () => {
  it('filters hooks by event before retrieval', () => {
    assert.deepEqual(buildSearchFilter({ type: 'hook', event: 'PreToolUse' }), ['type = "hook"', 'event = "PreToolUse"'])
  })
  it('ORs categories and source aliases, ANDs independent constraints', () => {
    assert.deepEqual(buildSearchFilter({ category: 'testing,design', marketplaceId: 'original', technology: 'Next.js' }), [
      ['categories = "testing"', 'categories = "design"'], ['marketplaceId = "original"', 'marketplace = "original"'], 'technologies = "Next.js"',
    ])
  })
  it('escapes quotes and backslashes rather than accepting filter syntax', () => {
    const input = 'evil\\" OR type = "plugin'
    assert.deepEqual(buildSearchFilter({ event: input }), [`event = ${JSON.stringify(input)}`])
  })
  it('has a deterministic tie-breaker for each explicit sort', () => {
    for (const sort of ['stars', 'installs', 'updated', 'newest', 'oldest', 'name', 'name-desc'] as const) assert.equal(buildSearchSort(sort)?.at(-1), 'objectID:asc')
    assert.deepEqual(buildSearchSort('installs'), ['installs:desc', 'objectID:asc'])
    assert.deepEqual(buildSearchSort('name-desc'), ['name:desc', 'objectID:asc'])
    assert.equal(buildSearchSort('relevance'), undefined)
  })
  it('keeps MCP source and verification constraints in the server query', () => {
    assert.deepEqual(buildSearchFilter({ sourceRegistry: 'docker', verification: 'verified' }), ['sourceRegistries = "docker"', 'verification = "verified"'])
  })
})

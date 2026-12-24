import { describe, it } from 'node:test'
import assert from 'node:assert/strict'
import { hydrateHitsByTypeAndSlug } from './search-hydration.ts'

describe('hydrateHitsByTypeAndSlug', () => {
  it('keeps plugin and skill records separate when they share a slug', () => {
    const hits = [
      { type: 'plugin', slug: 'shared' },
      { type: 'skill', slug: 'shared' },
    ]
    const records = [
      { type: 'skill', slug: 'shared', name: 'Shared skill' },
      { type: 'plugin', slug: 'shared', name: 'Shared plugin' },
    ]

    assert.deepEqual(hydrateHitsByTypeAndSlug(hits, records), [
      records[1],
      records[0],
    ])
  })

  it('picks the record from the marketplace the hit came from', () => {
    const hits = [{ type: 'plugin', slug: 'impeccable', marketplaceId: 'original' }]
    const records = [
      { type: 'plugin', slug: 'impeccable', marketplaceId: 'relisting' },
      { type: 'plugin', slug: 'impeccable', marketplaceId: 'original' },
    ]
    assert.deepEqual(hydrateHitsByTypeAndSlug(hits, records), [records[1]])
  })
  it('keeps source data when only another marketplace has the same slug', () => {
    const hit = { type: 'skill', slug: 'design', marketplaceId: 'community' }
    const local = { ...hit, marketplaceId: 'build-with-claude' }
    assert.deepEqual(hydrateHitsByTypeAndSlug([hit], [local], h => h), [hit])
  })
  it('preserves ranked hits with a source-backed fallback when hydration is unavailable', () => {
    const hits = [{ type: 'skill', slug: 'first' }, { type: 'skill', slug: 'second' }]
    assert.deepEqual(hydrateHitsByTypeAndSlug(hits, [], (hit) => hit), hits)
  })
})

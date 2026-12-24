import { describe, it } from 'node:test'
import assert from 'node:assert/strict'
import { pageMergedPlugins, sortPlugins } from './plugin-sort.ts'
import type { UnifiedPlugin } from './plugin-types'

function plugin(name: string, fields: Partial<UnifiedPlugin> = {}): UnifiedPlugin {
  return { type: 'skill', name, description: '', category: 'misc', tags: [], ...fields }
}

const names = (plugins: UnifiedPlugin[]) => plugins.map(p => p.name)

describe('sortPlugins', () => {
  it('orders by install count when sort is installs', () => {
    const sorted = sortPlugins([
      plugin('aaa-tool', { installs: 1 }),
      plugin('mmm-tool', { installs: 50 }),
      plugin('zzz-tool', { installs: 9999 }),
    ], 'installs')

    assert.deepEqual(names(sorted), ['zzz-tool', 'mmm-tool', 'aaa-tool'])
  })

  it('breaks install ties by stars, then name, and puts plugins without installs last', () => {
    const sorted = sortPlugins([
      plugin('local-skill'),
      plugin('b-tool', { installs: 10, stars: 1 }),
      plugin('a-tool', { installs: 10, stars: 1 }),
      plugin('c-tool', { installs: 10, stars: 5 }),
    ], 'installs')

    assert.deepEqual(names(sorted), ['c-tool', 'a-tool', 'b-tool', 'local-skill'])
  })

  it('keeps the other sorts unchanged', () => {
    const input = [
      plugin('beta', { stars: 3, installs: 1 }),
      plugin('alpha', { stars: 1, installs: 9 }),
    ]

    assert.deepEqual(names(sortPlugins(input, 'stars')), ['beta', 'alpha'])
    assert.deepEqual(names(sortPlugins(input, 'name')), ['alpha', 'beta'])
    assert.deepEqual(names(sortPlugins(input, 'relevance')), ['alpha', 'beta'])
    assert.deepEqual(names(input), ['beta', 'alpha'])
  })
})

// A fake DB: rows in their ORDER BY, served with offset/limit like the real query.
function fakeDb(rows: UnifiedPlugin[]) {
  const calls: Array<[number, number]> = []
  const fetchDbRows = async (offset: number, limit: number) => {
    calls.push([offset, limit])
    return rows.slice(offset, offset + limit)
  }
  return { fetchDbRows, calls }
}

// Deterministic pseudo-random numbers so a failure is reproducible.
function rng(seed: number) {
  return () => {
    seed = (seed * 1103515245 + 12345) % 2147483648
    return seed / 2147483648
  }
}

async function allPages(
  local: UnifiedPlugin[],
  db: UnifiedPlugin[],
  pageSize: number,
  sort: 'name' | 'installs' = 'name',
) {
  const out: UnifiedPlugin[] = []
  for (let offset = 0; offset < local.length + db.length + pageSize; offset += pageSize) {
    out.push(...await pageMergedPlugins({
      localPlugins: local, fetchDbRows: fakeDb(db).fetchDbRows, offset, limit: pageSize, sort,
    }))
  }
  return out
}

describe('pageMergedPlugins', () => {
  const dbRows = (n: number) =>
    Array.from({ length: n }, (_, i) => plugin(`db-${String(i).padStart(5, '0')}`, { type: 'plugin' }))

  it('reaches database rows past the first 1000', async () => {
    const { fetchDbRows } = fakeDb(dbRows(1500))
    const page = await pageMergedPlugins({
      localPlugins: [], fetchDbRows, offset: 1100, limit: 50, sort: 'name',
    })

    assert.deepEqual(names(page), dbRows(1500).slice(1100, 1150).map(p => p.name))
  })

  it('interleaves local plugins and keeps local rows over same-named database rows', async () => {
    const local = sortPlugins([
      plugin('db-00001', { type: 'plugin', author: 'local' }),
      plugin('db-00003-local', { type: 'plugin' }),
    ], 'name')
    const { fetchDbRows } = fakeDb(dbRows(5))
    const page = await pageMergedPlugins({ localPlugins: local, fetchDbRows, offset: 0, limit: 10, sort: 'name' })

    assert.deepEqual(names(page), ['db-00000', 'db-00001', 'db-00002', 'db-00003', 'db-00003-local', 'db-00004'])
    assert.equal(page[1].author, 'local')
  })

  it('puts local plugins first on a sort tie, like the stable re-sort did', async () => {
    const { fetchDbRows } = fakeDb([plugin('db-a', { type: 'plugin', stars: 5 }), plugin('db-b', { type: 'plugin', stars: 0 })])
    const local = [plugin('local-a', { type: 'plugin', stars: 5 })]
    const page = await pageMergedPlugins({ localPlugins: local, fetchDbRows, offset: 0, limit: 10, sort: 'stars' })

    assert.deepEqual(names(page), ['local-a', 'db-a', 'db-b'])
  })

  it('keeps same-named plugins from different sources and collapses relistings', async () => {
    const repository = 'https://github.com/a/design'
    const { fetchDbRows } = fakeDb([
      plugin('design', { type: 'plugin', repository, marketplaceId: 'one' }),
      plugin('design', { type: 'plugin', repository: repository + '/', marketplaceId: 'two' }),
      plugin('design', { type: 'plugin', repository: 'https://github.com/b/design' }),
    ])
    const local = [plugin('design', { type: 'plugin', marketplaceId: 'build-with-claude' })]
    const page = await pageMergedPlugins({ localPlugins: local, fetchDbRows, offset: 0, limit: 10, sort: 'name' })

    assert.deepEqual(page.map(p => p.marketplaceId ?? p.repository), ['build-with-claude', 'one', 'https://github.com/b/design'])
  })

  it('fetches only the rows a page needs', async () => {
    const { fetchDbRows, calls } = fakeDb(dbRows(5000))
    await pageMergedPlugins({ localPlugins: [], fetchDbRows, offset: 0, limit: 50, sort: 'name' })

    assert.deepEqual(calls, [[0, 100]])
  })

  it('keeps fetching when duplicate database rows use up a chunk', async () => {
    // The same plugin listed by 150 marketplaces collapses to one row.
    const rows = [
      ...Array.from({ length: 150 }, () => plugin('aaa-everywhere', { type: 'plugin' })),
      ...dbRows(100),
    ]
    const { fetchDbRows, calls } = fakeDb(rows)
    const page = await pageMergedPlugins({ localPlugins: [], fetchDbRows, offset: 0, limit: 50, sort: 'name' })

    assert.deepEqual(names(page), ['aaa-everywhere', ...dbRows(49).map(p => p.name)])
    assert.deepEqual(calls, [[0, 100], [100, 100]])
  })

  it('pages through every row exactly once, with duplicates and many page sizes', async () => {
    const random = rng(7)
    for (let round = 0; round < 40; round++) {
      const pick = () => `p${Math.floor(random() * 300)}`
      const local = sortPlugins(
        Array.from({ length: Math.floor(random() * 40) }, () => plugin(pick(), { type: 'plugin', installs: Math.floor(random() * 5) })),
        'installs',
      )
      const db = sortPlugins(
        Array.from({ length: Math.floor(random() * 400) }, () => plugin(pick(), { type: 'plugin', installs: Math.floor(random() * 5) })),
        'installs',
      )
      // Reference: the full merged list, deduped local-first like the server.
      const seen = new Set<string>()
      const expected = sortPlugins([...local, ...db].filter(p => {
        const key = `${p.type}:${p.name.toLowerCase()}`
        if (seen.has(key)) return false
        seen.add(key)
        return true
      }), 'installs')

      for (const pageSize of [1, 7, 50]) {
        const pages = await allPages(local, db, pageSize, 'installs')
        assert.deepEqual(pages, expected, `round ${round}, page size ${pageSize}`)
      }
    }
  })

  it('never repeats or skips a row when the database order differs from the JS sort', async () => {
    // Postgres collation can order names differently from localeCompare
    // (e.g. uppercase first); paging must still be consistent.
    const db = ['Zeta', 'Alpha', 'beta', 'Gamma', 'alpha2', 'delta'].map(n => plugin(n, { type: 'plugin' }))
    const local = sortPlugins([plugin('Beta-local', { type: 'plugin' }), plugin('omega', { type: 'plugin' })], 'name')
    const whole = await pageMergedPlugins({
      localPlugins: local, fetchDbRows: fakeDb(db).fetchDbRows, offset: 0, limit: 100, sort: 'name',
    })

    assert.equal(whole.length, 8)
    for (const pageSize of [1, 2, 3, 5]) {
      assert.deepEqual(names(await allPages(local, db, pageSize)), names(whole), `page size ${pageSize}`)
    }
  })
})

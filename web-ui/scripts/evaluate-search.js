#!/usr/bin/env node
/** Compare the original lexical configuration and discovery on the same local
 * repository corpus. This is a small, hand-labeled regression sample, not a
 * claim of catalog-wide precision. No request or run data is uploaded. */
const { Meilisearch } = require('meilisearch')
const host = process.env.SEARCH_LOCAL_HOST || 'http://127.0.0.1:7711'
const base = process.env.SEARCH_LOCAL_APP || 'http://127.0.0.1:3011'
for (const url of [host, base]) if (!['localhost', '127.0.0.1', '[::1]'].includes(new URL(url).hostname)) throw new Error('Evaluation is local only')
const client = new Meilisearch({ host })
const cases = [
  { query: 'I want to make my Next.js app accessible', expected: 'subagent__accessibility-specialist' },
  { query: 'Test my application with Playwright end-to-end tests', expected: 'skill__webapp-testing' },
  { query: 'Extract text and tables from PDF documents', expected: 'skill__pdf' },
  { query: 'Review my code for bugs and security vulnerabilities', expected: 'subagent__code-reviewer' },
  { query: 'frontend-design-pro', expected: 'plugin__frontend-design-pro' },
]
async function wait(task) {
  const done = await client.tasks.waitForTask(task.taskUid, { timeout: 60000 })
  if (done.status !== 'succeeded') throw new Error(done.error?.message || done.status)
}
async function main() {
  const source = await client.index('bwc_discovery_content').getDocuments({ limit: 1000 })
  if (!source.results.length || source.total > 1000) throw new Error('Run search:local first; this evaluation expects the bounded repository corpus')
  const docs = source.results.map((d) => {
    const { capabilities, technologies, evidence, requirements, discoveryText, enrichmentVersion, ...original } = d
    return original
  })
  const baseline = client.index('bwc_discovery_baseline')
  try { await client.getIndex('bwc_discovery_baseline') } catch { await wait(await client.createIndex('bwc_discovery_baseline', { primaryKey: 'objectID' })) }
  await wait(await baseline.updateSettings({
    searchableAttributes: ['name', 'description', 'category', 'tags', 'content'],
    rankingRules: ['words', 'typo', 'proximity', 'attribute', 'sort', 'exactness', 'stars:desc', 'installs:desc'],
    typoTolerance: { enabled: true, minWordSizeForTypos: { oneTypo: 4, twoTypos: 8 } },
  }))
  await wait(await baseline.deleteAllDocuments())
  await wait(await baseline.addDocuments(docs, { primaryKey: 'objectID' }))
  const rows = []
  for (const sample of cases) {
    const lexical = await baseline.search(sample.query, { limit: 5 })
    const response = await fetch(`${base}/api/discover`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ query: sample.query }) })
    if (!response.ok) throw new Error(`Discovery returned ${response.status}`)
    const discovery = await response.json()
    const rank = (items, key) => { const index = items.findIndex((r) => key(r) === sample.expected); return index < 0 ? null : index + 1 }
    rows.push({ query: sample.query, expected: sample.expected, lexicalRank: rank(lexical.hits, (d) => d.objectID), discoveryRank: rank(discovery.recommendations, (r) => r.item.objectID) })
  }
  const count = (key) => rows.filter((r) => r[key] !== null && r[key] <= 3).length
  const passed = rows.every((r) => r.discoveryRank !== null && r.discoveryRank <= 3)
  console.log(JSON.stringify({ corpus: docs.length, expectedResourceInTop3: { lexical: count('lexicalRank'), discovery: count('discoveryRank'), tasks: rows.length }, rows, passed, limitation: 'Five hand-labeled tasks over repository content; excludes database-only catalog records.' }, null, 2))
  if (!passed) process.exitCode = 1
}
main().catch((error) => { console.error(error.message); process.exitCode = 1 })

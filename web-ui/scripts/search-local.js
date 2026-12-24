#!/usr/bin/env node
/** Isolated, reproducible local search setup. It never reads .env.local and
 * refuses remote hosts or indexes outside its local verification namespace.
 * Start: docker run --name bwc-discovery-local -p 127.0.0.1:7711:7700
 *        -e MEILI_NO_ANALYTICS=true getmeili/meilisearch:v1.15.1
 * Run from web-ui: npm run search:local
 */
const path = require('node:path')
const { Meilisearch } = require('meilisearch')
const root = path.join(__dirname, '..')
process.chdir(root)
const host = process.env.SEARCH_LOCAL_HOST || 'http://127.0.0.1:7711'
if (!['127.0.0.1', 'localhost', '[::1]'].includes(new URL(host).hostname)) throw new Error('Local setup requires a loopback Meilisearch host')
process.env.MEILISEARCH_HOST = host
process.env.MEILISEARCH_API_KEY = 'local-discovery-verification'
process.env.MEILISEARCH_INDEX_PREFIX = 'bwc_discovery_'
// Importing the source loaders is safe; local-only transforms below do not
// query the database or execute any plugin/skill installation instructions.
const jiti = require('jiti')(__filename, { alias: { '@': root } })
const { subagentsToDocs, commandsToDocs, hooksToDocs, localSkillsToDocs, themesToDocs } = jiti('../lib/search/indexer.ts')
const { getLocalBuildWithClaudePlugins } = jiti('../lib/plugin-db-server.ts')
const { enrichDocument } = jiti('../lib/search/discovery.ts')
const { CONTENT_INDEX_SETTINGS, makeObjectID, makeSourceObjectID } = jiti('../lib/search/search-types.ts')
const c = new Meilisearch({ host })
const indexName = 'bwc_discovery_content'
const wait = async (task) => {
  const result = await c.tasks.waitForTask(task.taskUid, { timeout: 300000 })
  if (result.status !== 'succeeded') throw new Error(result.error?.message || result.status)
}
async function run() {
  try { await c.getIndex(indexName) } catch { await wait(await c.createIndex(indexName, { primaryKey: 'objectID' })) }
  const index = c.index(indexName)
  const plugins = getLocalBuildWithClaudePlugins().filter((p) => p.type === 'plugin').map((p) => ({
    objectID: makeObjectID('plugin', p.name), type: 'plugin', slug: p.name, name: p.name,
    description: p.description, category: p.category, categories: [p.category], tags: p.tags ?? [],
    marketplace: p.marketplaceName, marketplaceId: p.marketplaceId,
    stars: 0, installs: 0, updatedAt: 0, url: `/plugin/${p.name}`,
  }))
  const communityDocs = []
  const repos = process.argv.slice(2).filter(arg => arg.startsWith('--community-repo=')).map(arg => arg.split('=')[1])
  const { analyzeRepository } = jiti('../lib/indexer/repo-analyzer.ts')
  const { getGitHubClient } = jiti('../lib/github/client.ts')
  const { parseMarketplaceJson } = jiti('../lib/indexer/parser.ts')
  const github = getGitHubClient()
  // Public preview imports read raw files without spending a REST API request
  // per skill. Metadata and tree discovery still use the existing analyzer.
  github.fetchFileContent = async (repo, file) => {
    const response = await fetch('https://raw.githubusercontent.com/' + repo + '/HEAD/' + file, { signal: AbortSignal.timeout(15000) })
    if (!response.ok) throw new Error('Public source file returned ' + response.status)
    return response.text()
  }
  for (const repo of repos) {
    if (!/^[\w.-]+\/[\w.-]+$/.test(repo)) throw new Error('Expected owner/repository for --community-repo')
    const analysis = await analyzeRepository(repo)
    const repository = 'https://github.com/' + repo
    for (const skill of analysis.skills) communityDocs.push({
      objectID: makeSourceObjectID('skill', skill.slug, repository), type: 'skill', slug: skill.slug,
      name: skill.name, description: skill.description, content: skill.content?.slice(0, 12000),
      category: skill.category, categories: skill.category ? [skill.category] : [], tags: [],
      sourceUrl: skill.sourcePath ? repository + '/blob/HEAD/' + skill.sourcePath : repository,
      sourcePath: skill.sourcePath, marketplace: repo, marketplaceId: repo,
      stars: analysis.stars, installs: 0, updatedAt: 0,
      // The local database cannot resolve imported detail pages.
      url: skill.sourcePath ? repository + '/blob/HEAD/' + skill.sourcePath : repository,
    })
    for (const path of ['.claude-plugin/marketplace.json', '.claude-plugin/plugin.json']) {
      let raw
      try { raw = await github.fetchFileContent(repo, path) } catch { continue }
      const manifest = parseMarketplaceJson(raw, repo)
      if (!manifest) continue
      if (manifest.plugins.length === 1) {
        const parent = makeSourceObjectID('plugin', manifest.plugins[0].name, repository)
        for (const doc of communityDocs) if (doc.type === 'skill' && doc.marketplaceId === repo) doc.parentPluginId = parent
      }
      for (const plugin of manifest.plugins) communityDocs.push({
        objectID: makeSourceObjectID('plugin', plugin.name, repository), type: 'plugin', slug: plugin.name,
        name: plugin.name, description: plugin.description || '', tags: plugin.keywords || [],
        category: plugin.category, categories: plugin.category ? [plugin.category] : [],
        marketplace: repo, marketplaceId: repo, sourceUrl: repository, url: repository,
        stars: analysis.stars, installs: 0, updatedAt: 0,
      })
      break
    }
  }
  const docs = [...communityDocs, ...subagentsToDocs(), ...commandsToDocs(), ...hooksToDocs(), ...localSkillsToDocs(), ...themesToDocs(), ...plugins].map(enrichDocument)
  await wait(await index.updateSettings({ ...CONTENT_INDEX_SETTINGS, embedders: { catalog: {
    source: 'huggingFace', model: 'sentence-transformers/all-MiniLM-L6-v2',
    documentTemplate: '{{doc.discoveryText}}', documentTemplateMaxBytes: 2000,
  } } }))
  const currentIds = new Set(docs.map(doc => doc.objectID))
  for (const repo of repos) {
    const previous = await index.getDocuments({ filter: 'marketplaceId = ' + JSON.stringify(repo), fields: ['objectID'], limit: 1000 })
    const stale = previous.results.filter(doc => !currentIds.has(doc.objectID)).map(doc => doc.objectID)
    if (stale.length) await wait(await index.deleteDocuments(stale))
  }
  for (let offset = 0; offset < docs.length; offset += 250) await wait(await index.addDocuments(docs.slice(offset, offset + 250)))
  console.log(JSON.stringify({ host, index: indexName, documents: docs.length, communityRepositories: repos, types: docs.reduce((out, d) => { out[d.type] = (out[d.type] || 0) + 1; return out }, {}), embedder: 'catalog', model: 'sentence-transformers/all-MiniLM-L6-v2', note: 'Repository sources only; database-only marketplaces and MCP servers require a database snapshot.' }, null, 2))
}
run().then(() => process.exit(0)).catch((error) => { console.error(error.message); process.exit(1) })

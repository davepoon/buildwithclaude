import { getContentIndex } from './meilisearch-client'
import { MeilisearchApiError } from 'meilisearch'
import { CONTENT_INDEX_SETTINGS, HIGHLIGHT_PRE_TAG, HIGHLIGHT_POST_TAG, type SearchDocument } from './search-types'
import { broadCapability, interpretTask } from './discovery'
import { buildSearchFilter, buildSearchSort, type SearchFilters, type SearchSort } from './search-params'

export interface SearchOptions extends SearchFilters {
  query: string
  limit?: number
  offset?: number
  sort?: SearchSort
  /** Counts across types for this query, independent of the selected type. */
  typeFacets?: boolean
  /** Request semantic retrieval for a submitted task, including short tasks. */
  keywordsOnly?: boolean
  semantic?: boolean
}
export type SearchHit = SearchDocument & { _formatted?: Partial<SearchDocument>; _rankingScore?: number }
export interface SearchResult {
  items: SearchHit[]
  total: number
  limit: number
  offset: number
  hasMore: boolean
  facets: Record<string, Record<string, number>>
  source: 'meilisearch' | 'fallback'
  retrieval: 'keyword' | 'hybrid' | 'fallback'
}

let circuitUntil = 0
const CIRCUIT_TTL_MS = 30_000
// Bounds user-facing queries only; bulk indexing calls may legitimately take longer.
const queryTimeout = () => ({ signal: AbortSignal.timeout(5_000) })

/** Shared retrieval for global search and every catalog. Search settings are
 * provisioned separately; querying never mutates an index or its embedders. */
export async function searchContent(opts: SearchOptions, useTopic = true): Promise<SearchResult> {
  const limit = Math.min(100, Math.max(1, Math.floor(opts.limit || 20)))
  const offset = Math.min(CONTENT_INDEX_SETTINGS.pagination!.maxTotalHits!, Math.max(0, Math.floor(opts.offset || 0)))
  const topic = useTopic ? broadCapability(opts.query) : undefined
  const scoped = topic ? { ...opts, capability: topic } : opts
  const intent = opts.keywordsOnly ? undefined : interpretTask(opts.query)
  const index = getContentIndex()
  if (index && Date.now() >= circuitUntil) {
    const embedder = process.env.MEILISEARCH_SEARCH_EMBEDDER
    const useHybrid = Boolean(!topic && intent && embedder && opts.query.trim() && (intent.descriptive || opts.semantic) && (!opts.sort || opts.sort === 'relevance'))
    const query = topic ? '' : intent?.searchQuery ?? opts.query
    const filters = buildSearchFilter(scoped)
    if (intent?.descriptive && intent.capabilities.length) filters.push(intent.capabilities.map((c) => `capabilities = ${JSON.stringify(c)}`))
    const request = {
      offset, limit, filter: filters, sort: buildSearchSort(opts.sort && opts.sort !== 'relevance' ? opts.sort : topic ? 'stars' : opts.sort),
      facets: ['type', 'category', 'marketplace'],
      attributesToHighlight: ['name', 'description', 'content'],
      attributesToCrop: ['content'], cropLength: 30,
      highlightPreTag: HIGHLIGHT_PRE_TAG, highlightPostTag: HIGHLIGHT_POST_TAG,
      showRankingScore: true,
    }
    const ratio = Number(process.env.MEILISEARCH_SEARCH_SEMANTIC_RATIO ?? '0.5')
    const hybrid = useHybrid ? { embedder: embedder!, semanticRatio: Number.isFinite(ratio) ? Math.max(0, Math.min(1, ratio)) : 0.5 } : undefined
    try {
      let retrieval: SearchResult['retrieval'] = useHybrid ? 'hybrid' : 'keyword'
      const run = async () => {
        try {
          return await index.search<SearchDocument>(query, { ...request, ...(hybrid ? { hybrid, rankingScoreThreshold: 0.25 } : {}) }, queryTimeout())
        } catch (error) {
          if (!hybrid) throw error
          // Embedder unavailable/unconfigured: keep lexical search working.
          console.warn('[search] hybrid unavailable; retrying keyword retrieval')
          retrieval = 'keyword'
          return index.search<SearchDocument>(query, request, queryTimeout())
        }
      }
      const [res, counts] = await Promise.all([
        run(),
        opts.typeFacets && opts.type && opts.type !== 'all'
          ? index.search<SearchDocument>(query, { limit: 0, filter: [...buildSearchFilter({ ...scoped, type: 'all' }), ...(intent?.descriptive && intent.capabilities.length ? [intent.capabilities.map((c) => `capabilities = ${JSON.stringify(c)}`)] : [])], facets: ['type'], ...(hybrid ? { hybrid, rankingScoreThreshold: 0.25 } : {}) }, queryTimeout()).catch(() => null)
          : Promise.resolve(null),
      ])
      const total = res.estimatedTotalHits ?? res.hits.length
      // Nothing carries the capability here (e.g. terse marketplace blurbs): match the words instead.
      if (topic && total === 0) return searchContent(opts, false)
      const facets = res.facetDistribution ?? {}
      if (counts?.facetDistribution?.type) facets.type = counts.facetDistribution.type
      return { items: res.hits, total, limit, offset, hasMore: offset + res.hits.length < total, facets, source: 'meilisearch', retrieval }
    } catch (error) {
      console.error('[search] Meilisearch unavailable; using source fallback:', error instanceof Error ? error.message : 'request failed')
      // A 4xx is about this request, not the engine: it must not cut everyone over to the fallback.
      if (!(error instanceof MeilisearchApiError && error.response.status < 500)) circuitUntil = Date.now() + CIRCUIT_TTL_MS
    }
  }
  return fallbackSearch(opts, limit, offset)
}

// A short-lived source cache prevents reparsing thousands of Markdown files
// and rereading the database on every keystroke during an engine outage.
let fallbackCache: { expires: number; promise: Promise<SearchDocument[]> } | undefined
async function sourceDocs(): Promise<SearchDocument[]> {
  if (!fallbackCache || Date.now() >= fallbackCache.expires) {
    const promise = import('./indexer').then(({ allDocs }) => allDocs())
    fallbackCache = { expires: Date.now() + 60_000, promise }
    promise.catch(() => { fallbackCache = undefined })
  }
  return fallbackCache.promise
}

export async function fallbackSearch(opts: SearchOptions, limit: number, offset: number): Promise<SearchResult> {
  const docs = await sourceDocs()
  const topic = broadCapability(opts.query)
  const searchQuery = topic ? '' : opts.keywordsOnly ? opts.query : interpretTask(opts.query).searchQuery
  const words = searchQuery.toLowerCase().split(/\s+/).filter(Boolean)
  const q = opts.query.trim().toLowerCase()
  let filtered = docs.filter((d) => {
    const text = `${d.name} ${d.description} ${d.tags.join(' ')} ${d.content ?? ''}`.toLowerCase()
    return !words.length || words.every((w) => text.includes(w)) || d.name.toLowerCase() === q
  })
  const cats = opts.category?.split(',').map((c) => c.trim()).filter(Boolean) ?? []
  filtered = filtered.filter((d) =>
    (!cats.length || d.categories.some((c) => cats.includes(c))) &&
    (!opts.marketplaceId || opts.marketplaceId === 'all' || d.marketplaceId === opts.marketplaceId || d.marketplace === opts.marketplaceId) &&
    (!opts.marketplace || d.marketplace === opts.marketplace) &&
    (!opts.event || opts.event === 'all' || d.event === opts.event) &&
    (!opts.sourceRegistry || opts.sourceRegistry === 'all' || (d.sourceRegistries ?? [d.sourceRegistry]).includes(opts.sourceRegistry)) &&
    (!opts.verification || opts.verification === 'all' || d.verification === opts.verification) &&
    (!opts.technology || d.technologies?.includes(opts.technology)) &&
    (!(opts.capability || topic) || d.capabilities?.includes(opts.capability || topic!)),
  )
  const count = (items: SearchDocument[], key: 'type' | 'category' | 'marketplace') => {
    const values: Record<string, number> = {}
    for (const item of items) { const value = item[key]; if (value) values[value] = (values[value] ?? 0) + 1 }
    return values
  }
  const typeCounts = count(filtered, 'type')
  if (opts.type && opts.type !== 'all') filtered = filtered.filter((d) => d.type === opts.type)
  if (opts.types?.length) filtered = filtered.filter((d) => opts.types!.includes(d.type))
  const facets = { type: opts.typeFacets ? typeCounts : count(filtered, 'type'), category: count(filtered, 'category'), marketplace: count(filtered, 'marketplace') }
  const sorted = filtered.sort((a, b) => {
    let delta = 0
    switch (opts.sort && opts.sort !== 'relevance' ? opts.sort : topic ? 'stars' : opts.sort) {
      case 'stars': delta = b.stars - a.stars; break
      case 'installs': delta = b.installs - a.installs; break
      case 'updated': case 'newest': delta = b.updatedAt - a.updatedAt; break
      case 'oldest': delta = a.updatedAt - b.updatedAt; break
      case 'name': delta = a.name.localeCompare(b.name); break
      case 'name-desc': delta = b.name.localeCompare(a.name); break
      default: {
        const rank = (d: SearchDocument) => d.name.toLowerCase() === q ? 0 : d.name.toLowerCase().startsWith(q) ? 1 : 2
        delta = rank(a) - rank(b)
      }
    }
    return delta || a.objectID.localeCompare(b.objectID)
  })
  return { items: sorted.slice(offset, offset + limit), total: sorted.length, limit, offset, hasMore: offset + limit < sorted.length, facets, source: 'fallback', retrieval: 'fallback' }
}

import { searchContent } from './search-content'
import { getDbPluginsBySlugs, getLocalBuildWithClaudePlugins } from '@/lib/plugin-db-server'
import { getMarketplacesByNamespaces } from '@/lib/marketplace-server'
import type { UnifiedPlugin, PluginType } from '@/lib/plugin-types'
import type { MarketplaceRegistry } from '@/lib/marketplace-types'
import { hydrateHitsByTypeAndSlug } from './search-hydration'
import type { SearchSort } from './search-params'

/**
 * Meilisearch-backed search for the plugins/skills pages: rank via Meilisearch,
 * then hydrate full UnifiedPlugin records (DB + local Build with Claude) so the
 * cards keep all their fields (install commands, repos, etc.). Returns the same
 * envelope as getPluginsPaginated.
 */
export async function searchPluginsHydrated(opts: {
  query: string
  sort?: SearchSort
  type?: PluginType | 'all'
  category?: string
  marketplaceId?: string
  limit: number
  offset: number
}): Promise<{ plugins: UnifiedPlugin[]; total: number; limit: number; offset: number; hasMore: boolean }> {
  const res = await searchContent({
    query: opts.query,
    sort: opts.sort,
    type: !opts.type || opts.type === 'all' ? 'all' : opts.type,
    types: !opts.type || opts.type === 'all' ? ['plugin', 'skill', 'subagent', 'command', 'hook'] : undefined,
    category: opts.category,
    marketplaceId: opts.marketplaceId && opts.marketplaceId !== 'all' ? opts.marketplaceId : undefined,
    limit: opts.limit,
    offset: opts.offset,
  })

  const hits = res.items
  const dbList = await getDbPluginsBySlugs(hits.map((h) => h.slug))
  const dbByIdentity = new Set(dbList.map((p) => `${p.type}:${p.slug}:${p.marketplaceId}`))

  // Hydrate local Build with Claude items only if some hits weren't in the DB.
  const local = hits.some((h) => !dbByIdentity.has(`${h.type}:${h.slug}:${h.marketplaceId}`))
    ? getLocalBuildWithClaudePlugins().map((p) => ({ ...p, slug: p.slug ?? p.name }))
    : []

  const records = [...dbList, ...local].filter(
    (p): p is UnifiedPlugin & { slug: string } => Boolean(p.slug),
  )
  // The index already has enough source data to render a useful result when
  // Postgres is temporarily unavailable. Never drop hits or repeat an offset
  // just because hydration failed; installation remains source-provided.
  const plugins = hydrateHitsByTypeAndSlug<UnifiedPlugin & { slug: string }, (typeof hits)[number]>(hits, records, (hit) => ({
    detailUrl: hit.url, type: hit.type as PluginType, slug: hit.slug, name: hit.name, description: hit.description,
    category: hit.category ?? 'uncategorized', tags: hit.tags,
    marketplaceId: hit.marketplaceId, marketplaceName: hit.marketplace,
    repository: hit.sourceUrl ?? (hit.url.startsWith('http') ? hit.url : undefined),
    installCommand: hit.installCommand, stars: hit.stars, installs: hit.installs,
  }))

  return { plugins, total: res.total, limit: res.limit, offset: res.offset, hasMore: res.hasMore }
}

/**
 * Meilisearch-backed search for the marketplaces page (slug = namespace).
 * Returns the same envelope as getMarketplacesPaginated.
 */
export async function searchMarketplacesHydrated(opts: {
  query: string
  sort?: SearchSort
  limit: number
  offset: number
}): Promise<{ marketplaces: MarketplaceRegistry[]; total: number; hasMore: boolean }> {
  const res = await searchContent({
    query: opts.query,
    type: 'marketplace',
    sort: opts.sort,
    limit: opts.limit,
    offset: opts.offset,
  })
  const marketplaces = await getMarketplacesByNamespaces(res.items.map((h) => h.slug))
  return { marketplaces, total: res.total, hasMore: res.hasMore }
}

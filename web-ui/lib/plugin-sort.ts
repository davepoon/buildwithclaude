import type { UnifiedPlugin } from './plugin-types'

export type SortOption = 'relevance' | 'stars' | 'installs' | 'newest' | 'oldest' | 'name' | 'name-desc' | 'updated'

function pluginUpdatedAtMs(p: UnifiedPlugin): number | null {
  if (!p.updatedAt) return null
  const t = new Date(p.updatedAt).getTime()
  return Number.isNaN(t) ? null : t
}

type PluginComparator = (a: UnifiedPlugin, b: UnifiedPlugin) => number

/**
 * The comparator behind sortPlugins for the given sort option
 */
function pluginComparator(sort: SortOption, search?: string): PluginComparator {
  switch (sort) {
    case 'name':
      return (a, b) => a.name.localeCompare(b.name)
    case 'name-desc':
      return (a, b) => b.name.localeCompare(a.name)
    case 'stars':
      return (a, b) => (b.stars || 0) - (a.stars || 0)
    case 'installs':
      // Mirror the DB ORDER BY (installs DESC, stars DESC); name keeps ties stable
      return (a, b) =>
        (b.installs || 0) - (a.installs || 0) ||
        (b.stars || 0) - (a.stars || 0) ||
        a.name.localeCompare(b.name)
    case 'newest':
    case 'updated':
      return (a, b) => {
        const ta = pluginUpdatedAtMs(a)
        const tb = pluginUpdatedAtMs(b)
        if (ta === null && tb === null) return a.name.localeCompare(b.name)
        if (ta === null) return 1
        if (tb === null) return -1
        if (tb !== ta) return tb - ta
        return a.name.localeCompare(b.name)
      }
    case 'oldest':
      return (a, b) => {
        const ta = pluginUpdatedAtMs(a)
        const tb = pluginUpdatedAtMs(b)
        if (ta === null && tb === null) return a.name.localeCompare(b.name)
        if (ta === null) return -1
        if (tb === null) return 1
        if (ta !== tb) return ta - tb
        return a.name.localeCompare(b.name)
      }
    case 'relevance':
    default:
      if (search) {
        const searchLower = search.toLowerCase()
        return (a, b) => {
          // Exact name match first
          const aExact = a.name.toLowerCase() === searchLower ? 0 : 1
          const bExact = b.name.toLowerCase() === searchLower ? 0 : 1
          if (aExact !== bExact) return aExact - bExact

          // Name starts with search
          const aStarts = a.name.toLowerCase().startsWith(searchLower) ? 0 : 1
          const bStarts = b.name.toLowerCase().startsWith(searchLower) ? 0 : 1
          if (aStarts !== bStarts) return aStarts - bStarts

          // Name contains search
          const aContains = a.name.toLowerCase().includes(searchLower) ? 0 : 1
          const bContains = b.name.toLowerCase().includes(searchLower) ? 0 : 1
          if (aContains !== bContains) return aContains - bContains

          // Fall back to alphabetical
          return a.name.localeCompare(b.name)
        }
      }
      return (a, b) => a.name.localeCompare(b.name)
  }
}

/**
 * Sort plugins by the given sort option
 */
export function sortPlugins(plugins: UnifiedPlugin[], sort: SortOption, search?: string): UnifiedPlugin[] {
  return [...plugins].sort(pluginComparator(sort, search))
}

/**
 * Key the plugin list dedupes on: type + source + slug, like the search index.
 * Relistings of one repository's plugin collapse; same-named resources from
 * different sources stay separate. getPluginsPaginated counts the same key in SQL.
 */
export function pluginDedupeKey(
  p: Pick<UnifiedPlugin, 'type' | 'name' | 'slug' | 'repository' | 'marketplaceId' | 'marketplaceName'>,
): string {
  const source = (p.repository || p.marketplaceId || p.marketplaceName || '').replace(/\/$/, '')
  return `${p.type}:${source}:${p.slug || p.name}`.toLowerCase()
}

/**
 * One page of the local Build with Claude plugins merged with database rows.
 *
 * `localPlugins` must already be sorted with sortPlugins. `fetchDbRows(offset, limit)`
 * returns database rows in their ORDER BY for the same filters. The two lists
 * are merged like a merge sort, so the first N merged rows only ever need the
 * first N database rows (plus the ones dropped as duplicates). That keeps every
 * page consistent with the others, with no row repeated or skipped, even where
 * the database collation orders names a little differently from localeCompare.
 *
 * Duplicates follow the list's rule: a local plugin wins over a database row
 * with the same dedupe key, and the first database row wins over later ones.
 */
export async function pageMergedPlugins(options: {
  localPlugins: UnifiedPlugin[]
  fetchDbRows: (offset: number, limit: number) => Promise<UnifiedPlugin[]>
  offset: number
  limit: number
  sort: SortOption
  search?: string
}): Promise<UnifiedPlugin[]> {
  const { fetchDbRows, offset, limit, sort, search } = options
  const compare = pluginComparator(sort, search)
  const needed = offset + limit

  const seen = new Set<string>()
  const local = options.localPlugins.filter((p) => {
    const key = pluginDedupeKey(p)
    if (seen.has(key)) return false
    seen.add(key)
    return true
  })

  // A database row can be dropped as a duplicate of a local plugin, so fetch
  // enough to fill the page even if every local plugin shadows one.
  const chunkSize = Math.max(needed + local.length, 100)
  let dbOffset = 0
  let dbExhausted = false
  let dbQueue: UnifiedPlugin[] = []
  let localIndex = 0
  const merged: UnifiedPlugin[] = []

  while (merged.length < needed) {
    if (dbQueue.length === 0 && !dbExhausted) {
      const rows = await fetchDbRows(dbOffset, chunkSize)
      dbOffset += rows.length
      dbExhausted = rows.length < chunkSize
      dbQueue = rows.filter((p) => {
        const key = pluginDedupeKey(p)
        if (seen.has(key)) return false
        seen.add(key)
        return true
      })
      continue
    }

    const nextLocal = local[localIndex]
    const nextDb = dbQueue[0]
    if (!nextLocal && !nextDb) break

    // On a tie the local plugin goes first, as the stable re-sort did before.
    if (nextLocal && (!nextDb || compare(nextLocal, nextDb) <= 0)) {
      merged.push(nextLocal)
      localIndex++
    } else {
      merged.push(dbQueue.shift() as UnifiedPlugin)
    }
  }

  return merged.slice(offset, needed)
}

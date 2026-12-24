import { db } from '@/lib/db/client'
import { plugins, skills, marketplaces } from '@/lib/db/schema'
import { eq, ilike, or, sql, desc, asc, and, inArray, ne, type SQL } from 'drizzle-orm'
import type { UnifiedPlugin, PluginType } from './plugin-types'
import { safeDbQuery } from '@/lib/db/safe-query'

// Import local plugin loaders for Build with Claude plugins
import { getAllSubagents } from './subagents-server'
import { getAllCommands } from './commands-server'
import { getAllHooks } from './hooks-server'
import { getAllSkills } from './skills-server'
import { getAllPlugins as getLocalPlugins } from './plugins-server'

import { pageMergedPlugins, pluginDedupeKey, sortPlugins, type SortOption } from './plugin-sort'

export type { SortOption }

/** Allowed `sort` query values for `/api/plugins/list` — keep in sync with SortOption */
export const PLUGIN_LIST_SORT_OPTIONS: SortOption[] = [
  'relevance',
  'stars',
  'installs',
  'newest',
  'oldest',
  'name',
  'name-desc',
  'updated',
]

export interface PluginFilters {
  search?: string
  type?: PluginType | 'all'
  marketplaceId?: string
  category?: string
}

export interface PaginatedPlugins {
  plugins: UnifiedPlugin[]
  total: number
  limit: number
  offset: number
  hasMore: boolean
}

export interface MarketplaceOption {
  id: string
  name: string
  displayName: string
  pluginCount: number
}

const BUILD_WITH_CLAUDE_MARKETPLACE = 'Build with Claude'
const BUILD_WITH_CLAUDE_ID = 'build-with-claude'

// Cached for the process lifetime in production: these come from deploy-static
// local files, and reading hundreds of them on every plugins/skills request
// (and now every Meilisearch-hydrated search) is wasteful. Dev stays uncached so
// content edits hot-reload. Consumers only read, never mutate, the array.
let _localBwcPluginsCache: UnifiedPlugin[] | null = null

/**
 * Load all local Build with Claude plugins and convert to UnifiedPlugin format
 */
export function getLocalBuildWithClaudePlugins(): UnifiedPlugin[] {
  if (_localBwcPluginsCache && process.env.NODE_ENV === 'production') {
    return _localBwcPluginsCache
  }
  const results: UnifiedPlugin[] = []

  // Load subagents
  try {
    const subagents = getAllSubagents()
    for (const s of subagents) {
      results.push({
        type: 'subagent',
        name: s.name,
        description: s.description,
        category: s.category,
        tags: [],
        marketplaceId: BUILD_WITH_CLAUDE_ID,
        marketplaceName: BUILD_WITH_CLAUDE_MARKETPLACE,
      })
    }
  } catch (e) {
    console.warn('Error loading local subagents:', e)
  }

  // Load commands
  try {
    const commands = getAllCommands()
    for (const c of commands) {
      results.push({
        type: 'command',
        name: c.slug,
        description: c.description,
        category: c.category,
        tags: [],
        marketplaceId: BUILD_WITH_CLAUDE_ID,
        marketplaceName: BUILD_WITH_CLAUDE_MARKETPLACE,
      })
    }
  } catch (e) {
    console.warn('Error loading local commands:', e)
  }

  // Load hooks
  try {
    const hooks = getAllHooks()
    for (const h of hooks) {
      results.push({
        type: 'hook',
        name: h.name,
        description: h.description,
        category: h.category,
        tags: [],
        marketplaceId: BUILD_WITH_CLAUDE_ID,
        marketplaceName: BUILD_WITH_CLAUDE_MARKETPLACE,
      })
    }
  } catch (e) {
    console.warn('Error loading local hooks:', e)
  }

  // Load skills
  try {
    const skills = getAllSkills()
    for (const s of skills) {
      results.push({
        type: 'skill',
        name: s.name,
        description: s.description,
        category: s.category,
        tags: [],
        slug: s.slug,
        marketplaceId: BUILD_WITH_CLAUDE_ID,
        marketplaceName: BUILD_WITH_CLAUDE_MARKETPLACE,
      })
    }
  } catch (e) {
    console.warn('Error loading local skills:', e)
  }

  // Load plugins from marketplace.json
  try {
    const localPlugins = getLocalPlugins()
    for (const p of localPlugins) {
      results.push({
        type: 'plugin',
        name: p.name,
        description: p.description,
        category: p.category,
        tags: p.keywords || [],
        marketplaceId: BUILD_WITH_CLAUDE_ID,
        marketplaceName: BUILD_WITH_CLAUDE_MARKETPLACE,
        repository: p.repository,
        author: p.author?.name,
        version: p.version,
      })
    }
  } catch (e) {
    console.warn('Error loading local plugins:', e)
  }

  if (process.env.NODE_ENV === 'production') _localBwcPluginsCache = results
  return results
}

/**
 * Filter local plugins based on search/type/marketplace criteria
 */
function filterLocalPlugins(
  plugins: UnifiedPlugin[],
  options: {
    search?: string
    type?: PluginType | 'all'
    marketplaceId?: string
    category?: string
  }
): UnifiedPlugin[] {
  let filtered = plugins

  // Type filter
  if (options.type && options.type !== 'all') {
    filtered = filtered.filter(p => p.type === options.type)
  }

  // Marketplace filter - only include if 'all' or matching Build with Claude
  if (options.marketplaceId && options.marketplaceId !== 'all') {
    if (options.marketplaceId !== BUILD_WITH_CLAUDE_ID &&
        options.marketplaceId !== BUILD_WITH_CLAUDE_MARKETPLACE) {
      return [] // Not Build with Claude marketplace, return empty
    }
  }

  // Category filter (supports comma-separated categories with OR logic)
  if (options.category) {
    const categories = options.category.split(',').map(c => c.trim()).filter(Boolean)
    if (categories.length > 0) {
      filtered = filtered.filter(p => categories.includes(p.category || ''))
    }
  }

  // Search filter
  if (options.search) {
    const searchLower = options.search.toLowerCase()
    filtered = filtered.filter(p =>
      p.name.toLowerCase().includes(searchLower) ||
      p.description.toLowerCase().includes(searchLower) ||
      p.tags?.some(t => t.toLowerCase().includes(searchLower))
    )
  }

  return filtered
}

/**
 * Get paginated plugins from local files and database with optional filters
 * Hybrid approach: Local Build with Claude plugins are always loaded from files,
 * merged with database plugins from external marketplaces
 */
export async function getPluginsPaginated(options: {
  limit?: number
  offset?: number
  search?: string
  sort?: SortOption
  type?: PluginType | 'all'
  marketplaceId?: string
  category?: string
}): Promise<PaginatedPlugins> {
  const {
    limit = 50,
    offset = 0,
    search,
    sort = 'relevance',
    type = 'all',
    marketplaceId,
    category,
  } = options

  // Check if filtering to Build with Claude only
  const isBWCOnly = marketplaceId === BUILD_WITH_CLAUDE_ID ||
                    marketplaceId === BUILD_WITH_CLAUDE_MARKETPLACE

  // Check if filtering to a non-BWC marketplace (skip local plugins)
  const isOtherMarketplace = marketplaceId &&
                             marketplaceId !== 'all' &&
                             !isBWCOnly

  // 1. Get local Build with Claude plugins (always loaded from files)
  let localPlugins: UnifiedPlugin[] = []
  if (!isOtherMarketplace) {
    const allLocalPlugins = getLocalBuildWithClaudePlugins()
    localPlugins = filterLocalPlugins(allLocalPlugins, { search, type, marketplaceId, category })
    localPlugins = sortPlugins(localPlugins, sort, search)
  }

  // 2. If only Build with Claude, return local results directly
  if (isBWCOnly) {
    const paginatedLocal = localPlugins.slice(offset, offset + limit)
    return {
      plugins: paginatedLocal,
      total: localPlugins.length,
      limit,
      offset,
      hasMore: offset + paginatedLocal.length < localPlugins.length,
    }
  }

  // 3. For 'all' marketplaces or other marketplaces, also query database
  // Build where conditions for database query
  const conditions = []
  conditions.push(eq(plugins.active, true))
  // Exclude rejected submissions from listings
  conditions.push(ne(plugins.submissionStatus, 'rejected'))

  // Type filter
  if (type && type !== 'all') {
    conditions.push(eq(plugins.type, type))
  }

  // Marketplace filter for database (skip BWC since we handle it locally)
  if (marketplaceId && marketplaceId !== 'all') {
    // Only compare against marketplace_id (UUID column) if the value is a valid UUID
    const isUUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(marketplaceId)
    if (isUUID) {
      conditions.push(
        or(
          eq(plugins.marketplaceId, marketplaceId),
          eq(plugins.marketplaceName, marketplaceId)
        )
      )
    } else {
      conditions.push(eq(plugins.marketplaceName, marketplaceId))
    }
  }

  // Category filter (supports comma-separated categories with OR logic)
  if (category) {
    const categories = category.split(',').map(c => c.trim()).filter(Boolean)
    if (categories.length === 1) {
      conditions.push(sql`${categories[0]} = ANY(${plugins.categories})`)
    } else if (categories.length > 1) {
      // OR logic: plugin matches if ANY of its categories is in the selected list
      conditions.push(sql`${plugins.categories} && ARRAY[${sql.join(categories.map(c => sql`${c}`), sql`, `)}]::text[]`)
    }
  }

  // Search filter
  if (search) {
    const searchPattern = `%${search}%`
    conditions.push(
      or(
        ilike(plugins.name, searchPattern),
        ilike(plugins.description, searchPattern),
        sql`${search} = ANY(${plugins.keywords})`
      )
    )
  }

  // Determine sort order for database. Name orders compare lower(name) so the
  // database order follows the case-insensitive localeCompare used for local
  // plugins whatever the column collation is; every order ends on id, because
  // pages re-run the query with a growing LIMIT and ties must not reshuffle.
  const lowerName = sql`lower(${plugins.name})`
  let orderBy: SQL[]
  switch (sort) {
    case 'name':
      orderBy = [asc(lowerName), asc(plugins.name)]
      break
    case 'name-desc':
      orderBy = [desc(lowerName), desc(plugins.name)]
      break
    case 'newest':
      orderBy = [desc(plugins.updatedAt)]
      break
    case 'oldest':
      orderBy = [asc(plugins.updatedAt)]
      break
    case 'updated':
      orderBy = [desc(plugins.updatedAt)]
      break
    case 'stars':
      orderBy = [sql`COALESCE(${plugins.stars}, 0) DESC`]
      break
    case 'installs':
      orderBy = [sql`COALESCE(${plugins.installs}, 0) DESC, COALESCE(${plugins.stars}, 0) DESC`, asc(lowerName)]
      break
    case 'relevance':
    default:
      if (search) {
        orderBy = [sql`
          CASE
            WHEN ${plugins.name} ILIKE ${search} THEN 0
            WHEN ${plugins.name} ILIKE ${`${search}%`} THEN 1
            WHEN ${plugins.name} ILIKE ${`%${search}%`} THEN 2
            WHEN ${plugins.description} ILIKE ${`%${search}%`} THEN 3
            ELSE 4
          END,
          ${plugins.name} ASC, ${plugins.slug} ASC
        `]
      } else {
        orderBy = [asc(lowerName), asc(plugins.name)]
      }
      break
  }
  orderBy.push(asc(plugins.id))

  const whereClause = conditions.length > 0 ? and(...conditions) : undefined

  // 4. Merge local and DB plugins into one sorted list and cut the page from it.
  // DB rows are fetched in order only as far as this page needs, so every page
  // is reachable (the old single fetch stopped at 1000 rows).
  const fetchDbRows = async (dbOffset: number, dbLimit: number): Promise<UnifiedPlugin[]> => {
    const { data: rows } = await safeDbQuery(
      () => db
        .select({
          id: plugins.id,
          name: plugins.name,
          namespace: plugins.namespace,
          slug: plugins.slug,
          description: plugins.description,
          version: plugins.version,
          author: plugins.author,
          type: plugins.type,
          categories: plugins.categories,
          keywords: plugins.keywords,
          repository: plugins.repository,
          stars: plugins.stars,
          installs: plugins.installs,
          installCommand: plugins.installCommand,
          marketplaceId: plugins.marketplaceId,
          marketplaceName: plugins.marketplaceName,
          updatedAt: plugins.updatedAt,
        })
        .from(plugins)
        .where(whereClause)
        .orderBy(...orderBy)
        .limit(dbLimit)
        .offset(dbOffset),
      [] as any[],
      'getPluginsPaginated',
    )

    // Transform database results to UnifiedPlugin format
    return rows.map((p) => ({
      type: (p.type as PluginType) || 'plugin',
      name: p.name,
      description: p.description || '',
      category: p.categories?.[0] || 'uncategorized',
      tags: p.keywords || [],
      slug: p.slug,
      marketplaceId: p.marketplaceId || undefined,
      marketplaceName: p.marketplaceName || undefined,
      repository: p.repository || undefined,
      stars: p.stars,
      installs: p.installs,
      installCommand: p.installCommand || undefined,
      namespace: p.namespace,
      author: p.author || undefined,
      version: p.version || undefined,
      updatedAt:
        p.updatedAt instanceof Date
          ? p.updatedAt.toISOString()
          : p.updatedAt != null
            ? String(p.updatedAt)
            : undefined,
    }))
  }

  // 5. Count what the merged list holds: distinct DB rows by the same key the
  // merge dedupes on, plus local plugins that don't already have a DB row.
  const dedupeKey = sql<string>`lower(${plugins.type} || ':' || regexp_replace(coalesce(nullif(${plugins.repository}, ''), ${plugins.marketplaceId}::text, ${plugins.marketplaceName}, ''), '/$', '') || ':' || coalesce(nullif(${plugins.slug}, ''), ${plugins.name}))`
  const localKeys = Array.from(new Set(localPlugins.map(pluginDedupeKey)))

  const [paginatedResults, { data: [dbCountResult, localKeysInDb] }] = await Promise.all([
    pageMergedPlugins({ localPlugins, fetchDbRows, offset, limit, sort, search }),
    safeDbQuery<[{ count: number }[], { key: string }[]]>(
      () => Promise.all([
        db
          .select({ count: sql<number>`count(distinct ${dedupeKey})` })
          .from(plugins)
          .where(whereClause),
        localKeys.length
          ? db
              .selectDistinct({ key: dedupeKey })
              .from(plugins)
              .where(and(whereClause, inArray(dedupeKey, localKeys)))
          : Promise.resolve([] as { key: string }[]),
      ]),
      [[{ count: 0 }], []],
      'getPluginsPaginated:count',
    ),
  ])

  // Never report fewer rows than this page has already shown (e.g. when the
  // count query fails and falls back to 0).
  const total = Math.max(
    localKeys.length + Number(dbCountResult[0]?.count || 0) - localKeysInDb.length,
    offset + paginatedResults.length,
  )

  return {
    plugins: paginatedResults,
    total,
    limit,
    offset,
    hasMore: offset + paginatedResults.length < total,
  }
}

/**
 * Get list of marketplaces for filter dropdown
 * Includes Build with Claude (from local files), registered marketplaces, and plugin sources
 * When `type` is provided, counts only items of that type per marketplace
 */
export async function getPluginMarketplaces(type?: PluginType): Promise<MarketplaceOption[]> {
  const localPlugins = getLocalBuildWithClaudePlugins()
  const localFiltered = type ? localPlugins.filter(p => p.type === type) : localPlugins
  const localCount = localFiltered.length

  // Build conditions for DB queries scoped by type
  const typeConditions = type
    ? and(eq(plugins.active, true), eq(plugins.type, type))
    : eq(plugins.active, true)

  // For registered marketplaces, compute counts from the plugins table
  // (the stored pluginCount on marketplaces table is not type-aware)
  const { data: dbMarketplaceCounts } = await safeDbQuery(
    () => db
      .select({
        id: marketplaces.id,
        name: marketplaces.name,
        displayName: marketplaces.displayName,
        count: sql<number>`count(${plugins.id})`,
      })
      .from(marketplaces)
      .leftJoin(plugins, and(
        eq(plugins.marketplaceId, marketplaces.id),
        typeConditions,
        ne(plugins.submissionStatus, 'rejected'),
      ))
      .where(eq(marketplaces.active, true))
      .groupBy(marketplaces.id, marketplaces.name, marketplaces.displayName)
      .orderBy(desc(sql`count(${plugins.id})`)),
    [],
    'getPluginMarketplaces:marketplaces',
  )

  // Also get unique marketplaceNames from plugins not tied to a registered marketplace
  const { data: pluginMarketplaces } = await safeDbQuery(
    () => db
      .select({
        marketplaceName: plugins.marketplaceName,
        count: sql<number>`count(*)`,
      })
      .from(plugins)
      .where(and(typeConditions, ne(plugins.submissionStatus, 'rejected')))
      .groupBy(plugins.marketplaceName),
    [],
    'getPluginMarketplaces:pluginSources',
  )

  const results: MarketplaceOption[] = [{
    id: BUILD_WITH_CLAUDE_ID,
    name: BUILD_WITH_CLAUDE_ID,
    displayName: BUILD_WITH_CLAUDE_MARKETPLACE,
    pluginCount: localCount,
  }]

  const existingNames = new Set([BUILD_WITH_CLAUDE_MARKETPLACE])
  for (const m of dbMarketplaceCounts) {
    if (!existingNames.has(m.displayName)) {
      results.push({
        id: m.id,
        name: m.name,
        displayName: m.displayName,
        pluginCount: Number(m.count),
      })
      existingNames.add(m.displayName)
    }
  }

  for (const pm of pluginMarketplaces) {
    if (pm.marketplaceName && !existingNames.has(pm.marketplaceName)) {
      results.push({
        id: pm.marketplaceName,
        name: pm.marketplaceName,
        displayName: pm.marketplaceName,
        pluginCount: Number(pm.count),
      })
      existingNames.add(pm.marketplaceName)
    }
  }

  return results.sort((a, b) => b.pluginCount - a.pluginCount)
}

/**
 * Get plugin stats for the UI (matching plugin-server.ts format)
 * Merges local Build with Claude plugins with database plugins
 */
export async function getPluginStatsForUI(): Promise<{
  total: number
  subagents: number
  commands: number
  hooks: number
  skills: number
  plugins: number
}> {
  // Get local Build with Claude plugins
  const localPlugins = getLocalBuildWithClaudePlugins()

  // Count local plugins by type
  const localCounts = {
    subagents: 0,
    commands: 0,
    hooks: 0,
    skills: 0,
    plugins: 0,
  }

  for (const p of localPlugins) {
    switch (p.type) {
      case 'subagent':
        localCounts.subagents++
        break
      case 'command':
        localCounts.commands++
        break
      case 'hook':
        localCounts.hooks++
        break
      case 'skill':
        localCounts.skills++
        break
      case 'plugin':
      default:
        localCounts.plugins++
        break
    }
  }

  // Get database stats
  const { data: typeStats } = await safeDbQuery(
    () => db
      .select({
        type: plugins.type,
        count: sql<number>`count(*)`,
      })
      .from(plugins)
      .where(eq(plugins.active, true))
      .groupBy(plugins.type),
    [],
    'getPluginStatsForUI',
  )

  const dbCounts = {
    subagents: 0,
    commands: 0,
    hooks: 0,
    skills: 0,
    plugins: 0,
  }

  for (const stat of typeStats) {
    const count = Number(stat.count)

    switch (stat.type) {
      case 'subagent':
        dbCounts.subagents = count
        break
      case 'command':
        dbCounts.commands = count
        break
      case 'hook':
        dbCounts.hooks = count
        break
      case 'skill':
        dbCounts.skills = count
        break
      case 'plugin':
      case 'mcp':
      default:
        dbCounts.plugins += count
        break
    }
  }

  // Use local counts as the primary source (since we always load from local files)
  // Add database counts for types that might have additional external plugins
  // Note: We use MAX of local and db counts since local files are authoritative for BWC
  const counts = {
    total: 0,
    subagents: Math.max(localCounts.subagents, dbCounts.subagents),
    commands: Math.max(localCounts.commands, dbCounts.commands),
    hooks: Math.max(localCounts.hooks, dbCounts.hooks),
    skills: Math.max(localCounts.skills, dbCounts.skills),
    plugins: localCounts.plugins + dbCounts.plugins, // Plugins can be additive (external plugins)
  }

  counts.total = counts.subagents + counts.commands + counts.hooks + counts.skills + counts.plugins

  return counts
}

/**
 * Get plugin stats by type and marketplace
 */
export async function getPluginStats(): Promise<{
  total: number
  byType: Record<string, number>
  byMarketplace: Record<string, number>
}> {
  // Count by type
  const { data: typeStats2 } = await safeDbQuery(
    () => db
      .select({
        type: plugins.type,
        count: sql<number>`count(*)`,
      })
      .from(plugins)
      .where(eq(plugins.active, true))
      .groupBy(plugins.type),
    [],
    'getPluginStats:byType',
  )

  // Count by marketplace
  const { data: marketplaceStats } = await safeDbQuery(
    () => db
      .select({
        marketplaceName: plugins.marketplaceName,
        count: sql<number>`count(*)`,
      })
      .from(plugins)
      .where(eq(plugins.active, true))
      .groupBy(plugins.marketplaceName),
    [],
    'getPluginStats:byMarketplace',
  )

  const byType: Record<string, number> = {}
  let total = 0

  for (const stat of typeStats2) {
    byType[stat.type] = Number(stat.count)
    total += Number(stat.count)
  }

  const byMarketplace: Record<string, number> = {}
  for (const stat of marketplaceStats) {
    if (stat.marketplaceName) {
      byMarketplace[stat.marketplaceName] = Number(stat.count)
    }
  }

  return { total, byType, byMarketplace }
}

export interface PluginCategory {
  name: string
  count: number
}

/**
 * Get unique plugin categories with counts from all sources (local + database)
 * Returns semantic categories like development, ai-powered, workflow-automation, etc.
 */
export async function getPluginCategories(): Promise<PluginCategory[]> {
  const categoryCounts: Record<string, number> = {}

  // Get categories from database plugins (semantic categories)
  const { data: dbCategories } = await safeDbQuery(
    () => db
      .select({ category: sql<string>`unnest(${plugins.categories})` })
      .from(plugins)
      .where(and(
        eq(plugins.active, true),
        eq(plugins.type, 'plugin')
      )),
    [],
    'getPluginCategories',
  )

  // Count database categories
  for (const row of dbCategories) {
    if (row.category) {
      categoryCounts[row.category] = (categoryCounts[row.category] || 0) + 1
    }
  }

  // Also include local plugin categories
  const localPlugins = getLocalBuildWithClaudePlugins()
  const pluginsOnly = localPlugins.filter(p => p.type === 'plugin')
  for (const p of pluginsOnly) {
    const category = p.category || 'uncategorized'
    categoryCounts[category] = (categoryCounts[category] || 0) + 1
  }

  // Convert to array and sort by count descending
  return Object.entries(categoryCounts)
    .map(([name, count]) => ({ name, count }))
    .sort((a, b) => b.count - a.count)
}

/**
 * Count distinct, browsable items of a type so the browse-page header matches
 * what the user can actually find. This mirrors how the Meilisearch index (and
 * the paginated list) build their sets, so the `/skills` and `/plugins` headers,
 * the list below them, and the `/search` facet all agree:
 *   - active rows only
 *   - excludes rejected submissions (the listings hide these)
 *   - dedupes by slug — a plugin/skill listed under several marketplaces shares
 *     one slug and collapses to a single search doc (Meilisearch primary key),
 *     so we count `distinct slug`, not raw rows
 *   - adds local Build with Claude items whose slug isn't already a DB row
 *
 * `localSlugs` are the locally-sourced slugs of this type, keyed exactly as the
 * indexer keys them (so the local/DB overlap matches the index's dedupe).
 */
async function getDistinctActiveCount(type: PluginType, localSlugs: string[]): Promise<number> {
  const uniqueLocal = Array.from(new Set(localSlugs))
  const baseConditions = and(
    eq(plugins.active, true),
    eq(plugins.type, type),
    ne(plugins.submissionStatus, 'rejected'),
  )

  const { data } = await safeDbQuery<[{ n: number }[], { slug: string }[]]>(
    () => Promise.all([
      db
        .select({ n: sql<number>`count(distinct ${plugins.slug})` })
        .from(plugins)
        .where(baseConditions),
      // Which local slugs already exist as a DB row (so we don't double-count).
      uniqueLocal.length
        ? db
            .selectDistinct({ slug: plugins.slug })
            .from(plugins)
            .where(and(baseConditions, inArray(plugins.slug, uniqueLocal)))
        : Promise.resolve([] as { slug: string }[]),
    ]),
    [[{ n: 0 }], []],
    `getDistinctActiveCount:${type}`,
  )

  const dbDistinct = Number(data[0][0]?.n || 0)
  const localInDb = data[1].length
  return dbDistinct + (uniqueLocal.length - localInDb)
}

/**
 * Get total count of plugins (type='plugin' only) from all sources.
 * Distinct + rejected-excluded so it matches the /plugins list and /search.
 */
export async function getPluginOnlyCount(): Promise<number> {
  const localSlugs = getLocalBuildWithClaudePlugins()
    .filter(p => p.type === 'plugin')
    .map(p => p.slug ?? p.name)
  return getDistinctActiveCount('plugin', localSlugs)
}

/**
 * Get list of marketplaces for skill filter dropdown
 * Same as getPluginMarketplaces() but counts only type='skill' items
 */
export async function getSkillMarketplaces(): Promise<MarketplaceOption[]> {
  // Get local Build with Claude skill count
  const localPlugins = getLocalBuildWithClaudePlugins()
  const localSkillCount = localPlugins.filter(p => p.type === 'skill').length

  // Count actual skills from the plugins table, joined with marketplaces for display metadata
  const { data: dbSkillCounts } = await safeDbQuery(
    () => db
      .select({
        id: marketplaces.id,
        name: marketplaces.name,
        displayName: marketplaces.displayName,
        count: sql<number>`count(*)`,
      })
      .from(plugins)
      .innerJoin(marketplaces, eq(plugins.marketplaceId, marketplaces.id))
      .where(and(eq(plugins.active, true), eq(plugins.type, 'skill'), eq(marketplaces.active, true)))
      .groupBy(marketplaces.id, marketplaces.name, marketplaces.displayName)
      .orderBy(desc(sql`count(*)`)),
    [],
    'getSkillMarketplaces:joined',
  )

  // Also get skills with marketplaceName but no matching marketplaceId
  const { data: unmatchedSkills } = await safeDbQuery(
    () => db
      .select({
        marketplaceName: plugins.marketplaceName,
        count: sql<number>`count(*)`,
      })
      .from(plugins)
      .where(and(eq(plugins.active, true), eq(plugins.type, 'skill'), sql`${plugins.marketplaceId} IS NULL`))
      .groupBy(plugins.marketplaceName),
    [],
    'getSkillMarketplaces:unmatched',
  )

  // Start with Build with Claude from local files
  const results: MarketplaceOption[] = [{
    id: BUILD_WITH_CLAUDE_ID,
    name: BUILD_WITH_CLAUDE_ID,
    displayName: BUILD_WITH_CLAUDE_MARKETPLACE,
    pluginCount: localSkillCount,
  }]

  // Add DB marketplaces that actually have skills (skip Build with Claude as we handle it locally)
  const existingNames = new Set([BUILD_WITH_CLAUDE_MARKETPLACE])
  for (const m of dbSkillCounts) {
    if (!existingNames.has(m.displayName)) {
      results.push({
        id: m.id,
        name: m.name,
        displayName: m.displayName,
        pluginCount: Number(m.count),
      })
      existingNames.add(m.displayName)
    }
  }

  // Add any unmatched marketplace names from plugins that aren't already in results
  for (const pm of unmatchedSkills) {
    if (pm.marketplaceName && !existingNames.has(pm.marketplaceName)) {
      results.push({
        id: pm.marketplaceName,
        name: pm.marketplaceName,
        displayName: pm.marketplaceName,
        pluginCount: Number(pm.count),
      })
      existingNames.add(pm.marketplaceName)
    }
  }

  // Sort by count descending
  return results.sort((a, b) => b.pluginCount - a.pluginCount)
}

/**
 * Get unique skill categories with counts from all sources (local + database)
 */
export async function getSkillCategories(): Promise<PluginCategory[]> {
  const categoryCounts: Record<string, number> = {}

  // Get categories from database plugins where type='skill'
  const { data: dbSkillCategories } = await safeDbQuery(
    () => db
      .select({ category: sql<string>`unnest(${plugins.categories})` })
      .from(plugins)
      .where(and(
        eq(plugins.active, true),
        eq(plugins.type, 'skill')
      )),
    [],
    'getSkillCategories',
  )

  for (const row of dbSkillCategories) {
    if (row.category) {
      categoryCounts[row.category] = (categoryCounts[row.category] || 0) + 1
    }
  }

  // Also include local skill categories
  const localPlugins = getLocalBuildWithClaudePlugins()
  const skillsOnly = localPlugins.filter(p => p.type === 'skill')
  for (const p of skillsOnly) {
    const category = p.category || 'uncategorized'
    categoryCounts[category] = (categoryCounts[category] || 0) + 1
  }

  return Object.entries(categoryCounts)
    .map(([name, count]) => ({ name, count }))
    .sort((a, b) => b.count - a.count)
}

/**
 * Get total count of skills (type='skill' only) from all sources.
 * Distinct + rejected-excluded so it matches the /skills list and /search.
 * Local skills come from getAllSkills() — the same source the indexer uses
 * (localSkillsToDocs) — so the local/DB dedupe lines up with the index.
 */
export async function getSkillOnlyCount(): Promise<number> {
  const localSlugs = getAllSkills().map(s => s.slug)
  return getDistinctActiveCount('skill', localSlugs)
}

/**
 * Get skills paginated
 */
export async function getSkillsPaginated(options: {
  limit?: number
  offset?: number
  search?: string
  marketplaceId?: string
  category?: string
}): Promise<{
  skills: Array<{
    id: string
    name: string
    slug: string
    description: string | null
    category: string | null
    marketplaceName: string | null
    repository: string | null
  }>
  total: number
  hasMore: boolean
}> {
  const { limit = 50, offset = 0, search, marketplaceId, category } = options

  const conditions = [eq(skills.active, true)]

  if (marketplaceId) {
    conditions.push(eq(skills.marketplaceId, marketplaceId))
  }

  if (category) {
    conditions.push(eq(skills.category, category))
  }

  if (search) {
    const searchPattern = `%${search}%`
    const searchCondition = or(
      ilike(skills.name, searchPattern),
      ilike(skills.description, searchPattern)
    )
    if (searchCondition) {
      conditions.push(searchCondition)
    }
  }

  const whereClause = conditions.length > 0 ? and(...conditions) : undefined

  const { data: [results, countResult] } = await safeDbQuery(
    () => Promise.all([
      db
        .select({
          id: skills.id,
          name: skills.name,
          slug: skills.slug,
          description: skills.description,
          category: skills.category,
          marketplaceName: skills.marketplaceName,
          repository: skills.repository,
        })
        .from(skills)
        .where(whereClause)
        .orderBy(asc(skills.name))
        .limit(limit)
        .offset(offset),

      db
        .select({ count: sql<number>`count(*)` })
        .from(skills)
        .where(whereClause),
    ]),
    [[] as any[], [{ count: 0 }]],
    'getSkillsPaginated',
  )

  const total = Number(countResult[0]?.count || 0)

  return {
    skills: results,
    total,
    hasMore: offset + results.length < total,
  }
}

/**
 * Batch-hydrate DB plugins/skills by slug into UnifiedPlugin shape (the shape the
 * cards expect). Used by the Meilisearch-backed search path to turn ranked slugs
 * into full records. Order is NOT guaranteed; callers reorder by rank.
 */
export async function getDbPluginsBySlugs(slugs: string[]): Promise<UnifiedPlugin[]> {
  if (slugs.length === 0) return []
  const { data: rows } = await safeDbQuery(
    () =>
      db
        .select({
          name: plugins.name,
          namespace: plugins.namespace,
          slug: plugins.slug,
          description: plugins.description,
          version: plugins.version,
          author: plugins.author,
          type: plugins.type,
          categories: plugins.categories,
          keywords: plugins.keywords,
          repository: plugins.repository,
          stars: plugins.stars,
          installs: plugins.installs,
          installCommand: plugins.installCommand,
          marketplaceId: plugins.marketplaceId,
          marketplaceName: plugins.marketplaceName,
          updatedAt: plugins.updatedAt,
        })
        .from(plugins)
        .where(and(eq(plugins.active, true), inArray(plugins.slug, slugs))),
    [],
    'getDbPluginsBySlugs',
  )

  return rows.map((p) => ({
    type: (p.type as PluginType) || 'plugin',
    name: p.name,
    description: p.description || '',
    category: p.categories?.[0] || 'uncategorized',
    tags: p.keywords || [],
    slug: p.slug,
    marketplaceId: p.marketplaceId || undefined,
    marketplaceName: p.marketplaceName || undefined,
    repository: p.repository || undefined,
    stars: p.stars,
    installs: p.installs,
    installCommand: p.installCommand || undefined,
    namespace: p.namespace,
    author: p.author || undefined,
    version: p.version || undefined,
    updatedAt:
      p.updatedAt instanceof Date
        ? p.updatedAt.toISOString()
        : p.updatedAt != null
          ? String(p.updatedAt)
          : undefined,
  }))
}

/**
 * Get plugin by slug or name
 */
export async function getPluginBySlug(slug: string): Promise<UnifiedPlugin | null> {
  const { data: result } = await safeDbQuery(
    () => db
      .select()
      .from(plugins)
      .where(or(eq(plugins.slug, slug), eq(plugins.name, slug)))
      .limit(1),
    [],
    'getPluginBySlug',
  )

  if (!result.length) return null

  const p = result[0]
  return {
    type: (p.type as PluginType) || 'plugin',
    name: p.name,
    description: p.description || '',
    category: p.categories?.[0] || 'uncategorized',
    tags: p.keywords || [],
    marketplaceId: p.marketplaceId || undefined,
    marketplaceName: p.marketplaceName || undefined,
    repository: p.repository || undefined,
    stars: p.stars,
    installs: p.installs,
    installCommand: p.installCommand || undefined,
    namespace: p.namespace,
    author: p.author || undefined,
    version: p.version || undefined,
  }
}

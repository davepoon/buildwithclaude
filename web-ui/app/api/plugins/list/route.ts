import { NextRequest, NextResponse } from 'next/server'
import { getPluginsPaginated, PLUGIN_LIST_SORT_OPTIONS, type SortOption } from '@/lib/plugin-db-server'
import { searchPluginsHydrated } from '@/lib/search/search-hydrate'
import { isSearchEnabled } from '@/lib/search/meilisearch-client'
import type { PluginType } from '@/lib/plugin-types'

export const dynamic = 'force-dynamic'
const validTypes: (PluginType | 'all')[] = ['all', 'subagent', 'command', 'hook', 'skill', 'plugin']

/**
 * GET /api/plugins/list
 * Paginated plugin list with filtering
 */
export async function GET(request: NextRequest) {
  const searchParams = request.nextUrl.searchParams

  const limit = Math.min(100, Math.max(1, parseInt(searchParams.get('limit') || '50', 10) || 50))
  const offset = Math.max(0, parseInt(searchParams.get('offset') || '0', 10) || 0)
  const search = searchParams.get('search') || searchParams.get('q') || undefined
  const sortParam = searchParams.get('sort') as SortOption | null
  const sort =
    sortParam && PLUGIN_LIST_SORT_OPTIONS.includes(sortParam) ? sortParam : 'relevance'
  const typeParam = searchParams.get('type') as PluginType | 'all' | null
  const type = typeParam && validTypes.includes(typeParam) ? typeParam : 'all'
  const marketplaceId = searchParams.get('marketplaceId') || undefined
  const category = searchParams.get('category') || undefined

  try {
    // When there's a search query and Meilisearch is configured, rank with
    // Meilisearch (typo tolerance + relevance) then hydrate full records; the
    // browse/filter/sort path stays on Postgres.
    const result =
      search && isSearchEnabled()
        ? await searchPluginsHydrated({ query: search.slice(0, 500), sort, type, category, marketplaceId, limit, offset })
        : await getPluginsPaginated({ limit, offset, search, sort, type, marketplaceId, category })

    return NextResponse.json(result, {
      headers: { 'Cache-Control': 'public, s-maxage=60, stale-while-revalidate=300' }
    })
  } catch (error) {
    console.error('Error fetching plugins:', error)
    return NextResponse.json(
      { plugins: [], total: 0, limit, offset, hasMore: false, error: 'Could not load this catalog. Please retry.' },
      { status: 503 }
    )
  }
}

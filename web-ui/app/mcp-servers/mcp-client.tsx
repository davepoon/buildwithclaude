'use client'

import { CatalogDiscovery } from '@/components/catalog-discovery'
import { CarbonAd } from '@/components/carbon-ad'
import { useState, useMemo, useEffect, useRef } from 'react'
import { useSearchParams, useRouter } from 'next/navigation'
import { MCPCard } from '@/components/mcp-card'
import { CatalogSearchField, CatalogSearchProvider, CatalogSearchResults } from '@/components/catalog-search'
import { Loader2, Store } from 'lucide-react'
import { FilterBar, FilterHeading, FilterSearch, CategoryFilter, SingleSelectFilter, SortSelect } from '@/components/filter-controls'
import { useDebounce } from '@/hooks/use-debounce'
import { useSearch } from '@/hooks/use-search'
import type { SearchHit } from '@/lib/content-types'
import { type MCPServer, SOURCE_INDICATORS } from '@/lib/mcp-types'
import { type MCPCategoryMetadata } from '@/lib/mcp-server'

const ITEMS_PER_PAGE = 24
const AD_CELL = 'row-start-3 md:col-start-2 md:row-start-1 lg:col-start-3'

const SORT_OPTIONS = [
  { value: 'stars', label: 'Most Stars' },
  { value: 'newest', label: 'Newest' },
  { value: 'oldest', label: 'Oldest' },
  { value: 'name', label: 'A to Z' },
  { value: 'name-desc', label: 'Z to A' },
]

interface MCPPageClientProps {
  allServers: MCPServer[]
  categories: MCPCategoryMetadata[]
  popularServers?: MCPServer[]
  featuredServers?: MCPServer[]
  trendingServers?: MCPServer[]
}

function matchesSource(server: MCPServer, source: string): boolean {
  if (source === 'all') return true
  if (source === 'docker') {
    return server.source_registry?.type === 'docker' || server.docker_mcp_available === true
  }
  return server.source_registry?.type === source
}

export default function MCPPageClient({
  allServers,
  categories,
  popularServers = [],
  featuredServers = [],
}: MCPPageClientProps) {
  const searchParams = useSearchParams()
  const router = useRouter()
  const [selectedCategory, setSelectedCategory] = useState<string | 'all'>('all')
  const [selectedSource, setSelectedSource] = useState<string>('all')
  const [searchQuery, setSearchQuery] = useState('')
  const [displayCount, setDisplayCount] = useState(ITEMS_PER_PAGE)
  const [sortBy, setSortBy] = useState<'stars' | 'newest' | 'oldest' | 'name' | 'name-desc'>('stars')
  const loadMoreRef = useRef<HTMLDivElement>(null)

  // Meilisearch results: ranked slugs for the current query (null = browse mode).
  const debouncedQuery = useDebounce(searchQuery, 300)
  const search = useSearch<SearchHit>({
    endpoint: '/api/search', query: searchQuery, params: { type: 'mcp-server', category: selectedCategory === 'all' ? undefined : selectedCategory, source: selectedSource === 'all' ? undefined : selectedSource, sort: sortBy },
    pageSize: ITEMS_PER_PAGE, enabled: Boolean(searchQuery.trim()),
  })
  const isSearching = Boolean(debouncedQuery.trim())
  const searchedSlugs = useMemo(() => isSearching ? search.items.map((hit) => hit.slug) : null, [isSearching, search.items])
  const searching = search.loading


  useEffect(() => {
    const categoryParam = searchParams.get('category')
    const sourceParam = searchParams.get('source')
    const sortParam = searchParams.get('sort')
    if (categoryParam && categories.some((cat) => cat.id === categoryParam)) {
      setSelectedCategory(categoryParam)
    }
    if (sourceParam && ['official-mcp', 'docker'].includes(sourceParam)) {
      setSelectedSource(sourceParam)
    }
    if (sortParam && ['stars', 'newest', 'oldest', 'name', 'name-desc'].includes(sortParam)) {
      setSortBy(sortParam as typeof sortBy)
    }
    const qParam = searchParams.get('q')
    if (qParam) setSearchQuery(qParam)
  }, [searchParams, categories])

  const updateURL = (newParams: { category?: string | 'all'; source?: string; sort?: string; q?: string }) => {
    const params = new URLSearchParams(searchParams.toString())
    if (newParams.category !== undefined) {
      if (newParams.category === 'all') params.delete('category')
      else params.set('category', newParams.category)
    }
    if (newParams.source !== undefined) {
      if (newParams.source === 'all') params.delete('source')
      else params.set('source', newParams.source)
    }
    if (newParams.sort !== undefined) {
      if (newParams.sort === 'stars') params.delete('sort')
      else params.set('sort', newParams.sort)
    }
    if (newParams.q !== undefined) {
      if (newParams.q === '') params.delete('q')
      else params.set('q', newParams.q)
    }
    const qs = params.toString()
    router.replace(qs ? `/mcp-servers?${qs}` : '/mcp-servers', { scroll: false })
  }

  const handleCategoryChange = (category: string | 'all') => {
    setSelectedCategory(category)
    updateURL({ category })
  }

  const handleSourceChange = (source: string) => {
    setSelectedSource(source)
    updateURL({ source })
  }

  // Keep the URL in sync. Category/source filters and sorting run before pagination.
  useEffect(() => {
    updateURL({ q: debouncedQuery.trim() })
  }, [debouncedQuery]) // eslint-disable-line react-hooks/exhaustive-deps

  const bySlug = useMemo(() => new Map(allServers.map((s) => [s.path, s])), [allServers])

  const filteredServers = useMemo(() => {
    if (searchedSlugs !== null) {
      // Search mode: hydrate ranked items, then apply category + source filters.
      return searchedSlugs
        .map((slug) => bySlug.get(slug))
        .filter(Boolean)
        .filter((s) => {
          const server = s as MCPServer
          if (selectedCategory !== 'all' && server.category !== selectedCategory) return false
          if (!matchesSource(server, selectedSource)) return false
          return true
        }) as MCPServer[]
    }

    // Browse mode: full filter + sort over all servers.
    let filtered = allServers
    if (selectedCategory !== 'all') filtered = filtered.filter((s) => s.category === selectedCategory)
    if (selectedSource !== 'all') filtered = filtered.filter((s) => matchesSource(s, selectedSource))

    return [...filtered].sort((a, b) => {
      switch (sortBy) {
        case 'stars':
          return (b.stats?.github_stars || 0) - (a.stats?.github_stars || 0)
        case 'newest':
          return new Date(b.stats?.last_updated || 0).getTime() - new Date(a.stats?.last_updated || 0).getTime()
        case 'oldest':
          return new Date(a.stats?.last_updated || 0).getTime() - new Date(b.stats?.last_updated || 0).getTime()
        case 'name':
          return a.display_name.localeCompare(b.display_name)
        case 'name-desc':
          return b.display_name.localeCompare(a.display_name)
        default:
          return 0
      }
    })
  }, [searchedSlugs, bySlug, allServers, selectedCategory, selectedSource, sortBy])

  const sourceCounts = useMemo(() => {
    const officialMcp = allServers.filter((s) => s.source_registry?.type === 'official-mcp').length
    const docker = allServers.filter((s) => s.source_registry?.type === 'docker' || s.docker_mcp_available).length
    return { 'official-mcp': officialMcp, docker }
  }, [allServers])

  const categoryOptions = useMemo(
    () => categories.map((cat) => ({ value: cat.id, label: cat.displayName, count: cat.count })),
    [categories],
  )
  const sourceOptions = useMemo(
    () => [
      { value: 'official-mcp', label: `${SOURCE_INDICATORS['official-mcp'].icon} Official`, count: sourceCounts['official-mcp'] },
      { value: 'docker', label: `${SOURCE_INDICATORS.docker.icon} Docker`, count: sourceCounts.docker },
    ],
    [sourceCounts],
  )

  const hasActiveFilters = isSearching || selectedCategory !== 'all' || selectedSource !== 'all'
  // The ad goes in whichever grid is first on the page: Popular when browsing, the results grid otherwise.
  const hasPopular = !hasActiveFilters && popularServers.length > 0

  const displayedServers = isSearching ? filteredServers : filteredServers.slice(0, displayCount)
  const hasMore = isSearching ? search.hasMore : displayCount < filteredServers.length

  useEffect(() => {
    setDisplayCount(ITEMS_PER_PAGE)
  }, [searchedSlugs, selectedCategory, selectedSource, sortBy])

  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting && hasMore && !isSearching) {
          setDisplayCount((prev) => prev + ITEMS_PER_PAGE)
        }
      },
      { threshold: 0.1, rootMargin: '100px' },
    )
    if (loadMoreRef.current) observer.observe(loadMoreRef.current)
    return () => observer.disconnect()
  }, [hasMore, isSearching])


  return (
    <CatalogSearchProvider query={searchQuery} type="mcp-server" filters={{ category: selectedCategory, sourceRegistry: selectedSource }}>
    <div className="min-h-screen">
      <div className="container mx-auto px-4 py-12">
        {/* Header: the h1 docks into the sticky filter area while scrolling */}
        <FilterHeading>MCP Servers</FilterHeading>
        <p className="text-muted-foreground mb-10">{allServers.length} Model Context Protocol servers</p>

        {/* Search, category and source filters, and sort */}
        <FilterBar>
          <FilterSearch>
            <CatalogSearchField
              value={searchQuery}
              onValueChange={(value) => setSearchQuery(value)}
              placeholder="Search MCP servers..."
              aria-label="Search MCP servers"
            />
          </FilterSearch>
          <SingleSelectFilter
            icon={Store}
            value={selectedSource}
            options={sourceOptions}
            allLabel="All Sources"
            allCount={allServers.length}
            placeholder="Select source"
            searchPlaceholder="Search sources..."
            emptyText="No source found."
            onChange={handleSourceChange}
          />
          <SortSelect
            value={sortBy}
            options={SORT_OPTIONS}
            onChange={(value) => {
              setSortBy(value as typeof sortBy)
              updateURL({ sort: value })
            }}
          />
          {/* Category filter, single-select */}
          <CategoryFilter
            single
            selected={selectedCategory === 'all' ? [] : [selectedCategory]}
            options={categoryOptions}
            onChange={(next) => handleCategoryChange(next[0] ?? 'all')}
          />
        </FilterBar>
        <CatalogDiscovery type="mcp-server" onSelect={setSearchQuery} />
        <CatalogSearchResults>

        {/* Featured Sections - Only show when no filters/search active */}
        {!hasActiveFilters && (popularServers.length > 0 || featuredServers.length > 0) && (
          <div className="mb-12">
            {popularServers.length > 0 && (
              <div className="mb-10">
                <h2 className="text-xl font-medium mb-4">Popular</h2>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                  {/* The page's one ad sits in the first grid on the page, as a card */}
                  <CarbonAd className={AD_CELL} />
                  {popularServers.map((server) => (
                    <MCPCard key={server.path} server={server} />
                  ))}
                </div>
              </div>
            )}

            {featuredServers.length > 0 && (
              <div className="mb-10">
                <h2 className="text-xl font-medium mb-4">Featured</h2>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                  {featuredServers.map((server) => (
                    <MCPCard key={server.path} server={server} />
                  ))}
                </div>
              </div>
            )}

            <hr className="border-border/50" />
          </div>
        )}

        {!hasActiveFilters && (popularServers.length > 0 || featuredServers.length > 0) && (
          <h2 className="text-xl font-medium mb-4 mt-8">All Servers</h2>
        )}

        {search.error && isSearching && <div role="alert" className="mb-5 text-sm text-muted-foreground">Search could not load. <button type="button" onClick={search.retry} className="underline underline-offset-4">Try again</button></div>}
        {isSearching && !searching && !search.error && <p className="mb-4 text-sm text-muted-foreground">{search.total.toLocaleString()} matches · {search.items.length} loaded</p>}
        {/* Results count */}
        {hasActiveFilters && (
          <p className="text-sm text-muted-foreground mb-6">
            {filteredServers.length} result{filteredServers.length !== 1 ? 's' : ''}
            {selectedCategory !== 'all' && ` in ${categories.find((c) => c.id === selectedCategory)?.displayName || selectedCategory}`}
          </p>
        )}

        {/* Grid */}
        {filteredServers.length > 0 ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {!hasPopular && <CarbonAd className={AD_CELL} />}
            {displayedServers.map((server) => (
              <MCPCard key={server.path} server={server} />
            ))}
          </div>
        ) : (
          <div className="text-center py-16">
            <p className="text-muted-foreground">No MCP servers found</p>
          </div>
        )}

        {/* Load more trigger / Loading indicator */}
        <div ref={isSearching ? search.loadMoreRef : loadMoreRef} className="pt-8 flex justify-center">
          {hasMore && <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />}
          {!hasMore && displayedServers.length > 0 && (
            <p className="text-sm text-muted-foreground">
              Showing all {filteredServers.length} MCP servers
            </p>
          )}
        </div>
        </CatalogSearchResults>
      </div>
    </div>
    </CatalogSearchProvider>
  )
}

'use client'

import { CatalogDiscovery } from '@/components/catalog-discovery'
import { CarbonAd } from '@/components/carbon-ad'
import { useState, useMemo, useEffect, useRef } from 'react'
import { useSearchParams, useRouter } from 'next/navigation'
import { SubagentCard } from '@/components/subagent-card'
import { CatalogSearchField, CatalogSearchProvider, CatalogSearchResults } from '@/components/catalog-search'
import { Bot, Loader2 } from 'lucide-react'
import { FilterBar, FilterHeading, FilterSearch, CategoryFilter } from '@/components/filter-controls'
import { useDebounce } from '@/hooks/use-debounce'
import { useSearch } from '@/hooks/use-search'
import type { SearchHit } from '@/lib/content-types'
import { generateCategoryDisplayName } from '@/lib/subagents-types'
import type { Subagent, CategoryMetadata } from '@/lib/subagents-types'

const ITEMS_PER_PAGE = 24
// Ranked, server-paginated matches retain the existing catalog cards.

interface SubagentsPageClientProps {
  allSubagents: Subagent[]
  categories: CategoryMetadata[]
}

export default function SubagentsPageClient({ allSubagents, categories }: SubagentsPageClientProps) {
  const searchParams = useSearchParams()
  const router = useRouter()
  const [selectedCategory, setSelectedCategory] = useState<string | 'all'>('all')
  const [searchQuery, setSearchQuery] = useState('')
  const [displayCount, setDisplayCount] = useState(ITEMS_PER_PAGE)
  const loadMoreRef = useRef<HTMLDivElement>(null)

  // Meilisearch results: ordered slugs for the current query (null = browse mode).
  const debouncedQuery = useDebounce(searchQuery, 300)
  const search = useSearch<SearchHit>({
    endpoint: '/api/search', query: searchQuery, params: { type: 'subagent', marketplaceId: 'build-with-claude', category: selectedCategory === 'all' ? undefined : selectedCategory },
    pageSize: ITEMS_PER_PAGE, enabled: Boolean(searchQuery.trim()),
  })
  const isSearching = Boolean(debouncedQuery.trim())
  const searchedSlugs = useMemo(() => isSearching ? search.items.map((hit) => hit.slug) : null, [isSearching, search.items])
  const searching = search.loading


  // Initialize from URL on mount.
  useEffect(() => {
    const categoryParam = searchParams.get('category')
    if (categoryParam && categories.some((cat) => cat.id === categoryParam)) {
      setSelectedCategory(categoryParam)
    }
    const qParam = searchParams.get('q')
    if (qParam) setSearchQuery(qParam)
  }, [searchParams, categories])

  const updateURL = (next: { category?: string | 'all'; q?: string }) => {
    const params = new URLSearchParams(searchParams.toString())
    if (next.category !== undefined) {
      if (next.category === 'all') params.delete('category')
      else params.set('category', next.category)
    }
    if (next.q !== undefined) {
      if (next.q === '') params.delete('q')
      else params.set('q', next.q)
    }
    const qs = params.toString()
    router.replace(qs ? `/subagents?${qs}` : '/subagents', { scroll: false })
  }

  const handleCategoryChange = (category: string | 'all') => {
    setSelectedCategory(category)
    updateURL({ category })
  }

  // Keep the query URL in sync with the shared search lifecycle.
  useEffect(() => {
    updateURL({ q: debouncedQuery.trim() })
  }, [debouncedQuery]) // eslint-disable-line react-hooks/exhaustive-deps

  const categoryOptions = useMemo(
    () => categories.map((cat) => ({ value: cat.id, label: cat.displayName, count: cat.count })),
    [categories],
  )

  const bySlug = useMemo(() => new Map(allSubagents.map((s) => [s.slug, s])), [allSubagents])

  const filteredSubagents = useMemo(() => {
    if (searchedSlugs !== null) {
      // Search mode: hydrate full items in Meilisearch's ranked order.
      return searchedSlugs.map((slug) => bySlug.get(slug)).filter(Boolean) as Subagent[]
    }
    // Browse mode: category filter over the full (alphabetical) list.
    return selectedCategory === 'all'
      ? allSubagents
      : allSubagents.filter((s) => s.category === selectedCategory)
  }, [searchedSlugs, bySlug, allSubagents, selectedCategory])

  const displayedSubagents = isSearching ? filteredSubagents : filteredSubagents.slice(0, displayCount)
  const hasMore = isSearching ? search.hasMore : displayCount < filteredSubagents.length

  useEffect(() => {
    setDisplayCount(ITEMS_PER_PAGE)
  }, [selectedCategory, searchedSlugs])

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
    <CatalogSearchProvider query={searchQuery} type="subagent" filters={{ category: selectedCategory }}>
    <div className="min-h-screen">
      <div className="container mx-auto px-4 py-12">
        {/* Header: the h1 docks into the sticky filter area while scrolling */}
        <FilterHeading>
          <Bot className="h-8 w-8 text-blue-500" />
          Subagents
        </FilterHeading>
        <p className="text-muted-foreground mb-10">{allSubagents.length} specialized AI agents</p>

        {/* Search and category filter */}
        <FilterBar>
          <FilterSearch>
            <CatalogSearchField
              placeholder="Search subagents..."
              aria-label="Search subagents"
              value={searchQuery}
              onValueChange={(value) => setSearchQuery(value)}
            />
          </FilterSearch>
          {/* Category filter, single-select */}
          <CategoryFilter
            single
            selected={selectedCategory === 'all' ? [] : [selectedCategory]}
            options={categoryOptions}
            onChange={(next) => handleCategoryChange(next[0] ?? 'all')}
          />
        </FilterBar>
        <CatalogDiscovery type="subagent" onSelect={setSearchQuery} />
        <CatalogSearchResults>

        {search.error && isSearching && <div role="alert" className="mb-5 text-sm text-muted-foreground">Search could not load. <button type="button" onClick={search.retry} className="underline underline-offset-4">Try again</button></div>}
        {isSearching && !searching && !search.error && <p className="mb-4 text-sm text-muted-foreground">{search.total.toLocaleString()} matches · {search.items.length} loaded</p>}
        {/* Results count */}
        {(selectedCategory !== 'all' || isSearching) && (
          <p className="text-sm text-muted-foreground mb-6">
            {filteredSubagents.length} result{filteredSubagents.length !== 1 ? 's' : ''}
            {selectedCategory !== 'all' && ` in ${generateCategoryDisplayName(selectedCategory)}`}
          </p>
        )}

        {/* Grid */}
        {filteredSubagents.length > 0 ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {/* The page's one ad sits in the grid as a card: top right on desktop, after two cards on phones */}
            <CarbonAd className="row-start-3 md:col-start-2 md:row-start-1 lg:col-start-3" />
            {displayedSubagents.map((subagent) => (
              <SubagentCard key={subagent.slug} subagent={subagent} />
            ))}
          </div>
        ) : (
          <div className="text-center py-16">
            <p className="text-muted-foreground">No subagents found</p>
          </div>
        )}

        {/* Load more trigger / Loading indicator */}
        <div ref={isSearching ? search.loadMoreRef : loadMoreRef} className="pt-8 flex justify-center">
          {hasMore && <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />}
          {!hasMore && displayedSubagents.length > 0 && (
            <p className="text-sm text-muted-foreground">
              Showing all {filteredSubagents.length} subagents
            </p>
          )}
        </div>
        </CatalogSearchResults>
      </div>
    </div>
    </CatalogSearchProvider>
  )
}

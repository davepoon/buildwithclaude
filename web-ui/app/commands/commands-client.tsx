'use client'

import { CatalogDiscovery } from '@/components/catalog-discovery'
import { CarbonAd } from '@/components/carbon-ad'
import { useState, useMemo, useEffect, useRef } from 'react'
import { useSearchParams, useRouter } from 'next/navigation'
import { CommandCard } from '@/components/command-card'
import { CatalogSearchField, CatalogSearchProvider, CatalogSearchResults } from '@/components/catalog-search'
import { Terminal, Loader2 } from 'lucide-react'
import { FilterBar, FilterHeading, FilterSearch, CategoryFilter } from '@/components/filter-controls'
import { useDebounce } from '@/hooks/use-debounce'
import { useSearch } from '@/hooks/use-search'
import type { SearchHit } from '@/lib/content-types'
import { generateCategoryDisplayName } from '@/lib/commands-types'
import type { Command, CategoryMetadata } from '@/lib/commands-types'

const ITEMS_PER_PAGE = 24

interface CommandsPageClientProps {
  allCommands: Command[]
  categories: CategoryMetadata[]
}

export default function CommandsPageClient({ allCommands, categories }: CommandsPageClientProps) {
  const searchParams = useSearchParams()
  const router = useRouter()
  const [selectedCategory, setSelectedCategory] = useState<string | 'all'>('all')
  const [searchQuery, setSearchQuery] = useState('')
  const [displayCount, setDisplayCount] = useState(ITEMS_PER_PAGE)
  const loadMoreRef = useRef<HTMLDivElement>(null)

  const debouncedQuery = useDebounce(searchQuery, 300)
  const search = useSearch<SearchHit>({
    endpoint: '/api/search', query: searchQuery, params: { type: 'command', marketplaceId: 'build-with-claude', category: selectedCategory === 'all' ? undefined : selectedCategory },
    pageSize: ITEMS_PER_PAGE, enabled: Boolean(searchQuery.trim()),
  })
  const isSearching = Boolean(debouncedQuery.trim())
  const searchedSlugs = useMemo(() => isSearching ? search.items.map((hit) => hit.slug) : null, [isSearching, search.items])
  const searching = search.loading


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
    router.replace(qs ? `/commands?${qs}` : '/commands', { scroll: false })
  }

  const handleCategoryChange = (category: string | 'all') => {
    setSelectedCategory(category)
    updateURL({ category })
  }

  useEffect(() => {
    updateURL({ q: debouncedQuery.trim() })
  }, [debouncedQuery]) // eslint-disable-line react-hooks/exhaustive-deps

  const categoryOptions = useMemo(
    () => categories.map((cat) => ({ value: cat.id, label: cat.displayName, count: cat.count })),
    [categories],
  )

  const bySlug = useMemo(() => new Map(allCommands.map((c) => [c.slug, c])), [allCommands])

  const filteredCommands = useMemo(() => {
    if (searchedSlugs !== null) {
      return searchedSlugs.map((slug) => bySlug.get(slug)).filter(Boolean) as Command[]
    }
    return selectedCategory === 'all'
      ? allCommands
      : allCommands.filter((c) => c.category === selectedCategory)
  }, [searchedSlugs, bySlug, allCommands, selectedCategory])

  const displayedCommands = isSearching ? filteredCommands : filteredCommands.slice(0, displayCount)
  const hasMore = isSearching ? search.hasMore : displayCount < filteredCommands.length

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
    <CatalogSearchProvider query={searchQuery} type="command" filters={{ category: selectedCategory }}>
    <div className="min-h-screen">
      <div className="container mx-auto px-4 py-12">
        {/* Header: the h1 docks into the sticky filter area while scrolling */}
        <FilterHeading>
          <Terminal className="h-8 w-8 text-green-500" />
          Commands
        </FilterHeading>
        <p className="text-muted-foreground mb-10">{allCommands.length} slash commands</p>

        {/* Search and category filter */}
        <FilterBar>
          <FilterSearch>
            <CatalogSearchField
              placeholder="Search commands..."
              aria-label="Search commands"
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
        <CatalogDiscovery type="command" onSelect={setSearchQuery} />
        <CatalogSearchResults>

        {search.error && isSearching && <div role="alert" className="mb-5 text-sm text-muted-foreground">Search could not load. <button type="button" onClick={search.retry} className="underline underline-offset-4">Try again</button></div>}
        {isSearching && !searching && !search.error && <p className="mb-4 text-sm text-muted-foreground">{search.total.toLocaleString()} matches · {search.items.length} loaded</p>}
        {/* Results count */}
        {(selectedCategory !== 'all' || isSearching) && (
          <p className="text-sm text-muted-foreground mb-6">
            {filteredCommands.length} result{filteredCommands.length !== 1 ? 's' : ''}
            {selectedCategory !== 'all' && ` in ${generateCategoryDisplayName(selectedCategory)}`}
          </p>
        )}

        {/* Grid */}
        {filteredCommands.length > 0 ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {/* The page's one ad sits in the grid as a card: top right on desktop, after two cards on phones */}
            <CarbonAd className="row-start-3 md:col-start-2 md:row-start-1 lg:col-start-3" />
            {displayedCommands.map((command) => (
              <CommandCard key={command.slug} command={command} />
            ))}
          </div>
        ) : (
          <div className="text-center py-16">
            <p className="text-muted-foreground">No commands found</p>
          </div>
        )}

        {/* Load more trigger / Loading indicator */}
        <div ref={isSearching ? search.loadMoreRef : loadMoreRef} className="pt-8 flex justify-center">
          {hasMore && <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />}
          {!hasMore && displayedCommands.length > 0 && (
            <p className="text-sm text-muted-foreground">
              Showing all {filteredCommands.length} commands
            </p>
          )}
        </div>
        </CatalogSearchResults>
      </div>
    </div>
    </CatalogSearchProvider>
  )
}

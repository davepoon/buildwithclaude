'use client'

import { CarbonAd } from '@/components/carbon-ad'
import { useEffect, useMemo, useState } from 'react'
import { Loader2, Search as SearchIcon } from 'lucide-react'
import { AiSearchResults } from '@/components/ai-search-results'
import { SearchAiMode, type SearchMode } from '@/components/search-ai-mode'
import { CatalogDiscovery } from '@/components/catalog-discovery'
import { useDebounce } from '@/hooks/use-debounce'
import { SearchBar } from '@/components/search-bar'
import { SearchResultCard } from '@/components/search-result-card'
import { useSearch } from '@/hooks/use-search'
import { cn } from '@/lib/utils'
import {
  TYPE_LABELS_PLURAL,
  TYPE_ORDER,
  type ContentType,
  type SearchHit,
} from '@/lib/content-types'

export default function SearchClient({ initialQuery, initialType, initialMode }: { initialQuery: string; initialType: ContentType | 'all'; initialMode: SearchMode }) {
  const [query, setQuery] = useState(initialQuery)
  const [type, setType] = useState(initialType)

  const [mode, setMode] = useState(initialMode)
  useEffect(() => {
    setQuery(initialQuery)
    setType(initialType)
    setMode(initialMode)
  }, [initialQuery, initialType, initialMode])
  const question = mode === 'question'
  const settledQuery = useDebounce(query.trim(), 250)
  useEffect(() => {
    const sp = new URLSearchParams()
    sp.set('mode', mode)
    if (settledQuery) sp.set('q', settledQuery)
    if (type !== 'all') sp.set('type', type)
    window.history.replaceState(window.history.state, '', sp.size ? '/search?' + sp : '/search')
  }, [settledQuery, type, mode])

  // Keep the type out of params when "all" so it isn't sent/synced.
  const params = useMemo(() => ({ typeFacets: 'true', mode: 'keywords', type: type === 'all' ? undefined : type }), [type])

  const { items, hasMore, loading, error, total, facets, loadMoreRef } = useSearch<SearchHit>({
    endpoint: '/api/search',
    query,
    params,
    resultsKey: 'hits',
    pageSize: 24,
    enabled: !question,
    fetchOnMount: true,
  })

  const typeFacets = facets.type ?? {}
  const tabs: { value: ContentType | 'all'; label: string; count?: number }[] = [
    { value: 'all', label: 'All', count: !question && type === 'all' ? total : undefined },
    ...TYPE_ORDER.filter((t) => question || t === type || (typeFacets[t] ?? 0) > 0).map((t) => ({
      value: t,
      label: TYPE_LABELS_PLURAL[t],
      count: question ? undefined : typeFacets[t],
    })),
  ]

  const trimmed = query.trim()

  return (
    <div className="min-h-screen">
      <div className="container mx-auto px-4 py-12">
        <div className="mb-6">
          <h1 className="text-display-2 mb-2 flex items-center gap-3">
            <SearchIcon className="h-8 w-8 text-primary" />
            Search
          </h1>
          <p className="text-muted-foreground">
            Search across plugins, skills, subagents, commands, hooks, MCP servers, marketplaces, and themes.
          </p>
        </div>

        <div className="mb-6 max-w-2xl">
          <SearchBar action={<SearchAiMode mode={mode} onChange={setMode} />} value={query} onChange={setQuery} placeholder={question ? 'Ask a question…' : 'Search names or keywords…'} />
        </div>

        {!trimmed && <CatalogDiscovery type={type === 'all' ? undefined : type} onSelect={text => { setMode('question'); setQuery(text) }} />}
        {/* Type facet tabs */}
        <div className="mb-8 flex flex-wrap gap-2">
          {tabs.map((tab) => (
            <button
              key={tab.value}
              onClick={() => setType(tab.value)}
              className={cn(
                'rounded-md px-3 py-1.5 text-sm transition-colors',
                type === tab.value
                  ? 'bg-primary/10 font-medium text-primary'
                  : 'text-muted-foreground hover:bg-muted/50 hover:text-foreground',
              )}
            >
              {tab.label}
              {typeof tab.count === 'number' && (
                <span className="ml-1.5 text-xs opacity-70">{tab.count.toLocaleString()}</span>
              )}
            </button>
          ))}
        </div>

        {question ? <AiSearchResults query={query} type={type} /> : <>
        {trimmed && !loading && (
          <p className="mb-6 text-sm text-muted-foreground">
            {total.toLocaleString()} result{total !== 1 ? 's' : ''} for “{trimmed}”
          </p>
        )}

        {error && (
          <p className="mb-6 text-sm text-muted-foreground">
            Search is temporarily unavailable. Please try again.
          </p>
        )}

        {items.length > 0 ? (
          <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
            {/* The page's one ad sits in the grid as a card: top right on desktop, after two cards on phones */}
            <CarbonAd className="row-start-3 md:col-start-2 md:row-start-1 lg:col-start-3" />
            {items.map((hit) => (
              <SearchResultCard key={hit.objectID} hit={hit} />
            ))}
          </div>
        ) : !loading && trimmed ? (
          <div className="py-16 text-center">
            <p className="text-muted-foreground">No results found for “{trimmed}”.</p>
          </div>
        ) : null}

        <div ref={loadMoreRef} className="flex justify-center pt-8">
          {loading && (
            <div className="flex items-center gap-2 text-muted-foreground">
              <Loader2 className="h-5 w-5 animate-spin" />
              <span>Loading…</span>
            </div>
          )}
          {!hasMore && items.length > 0 && !loading && (
            <p className="text-sm text-muted-foreground">
              Showing all {items.length.toLocaleString()} result{items.length !== 1 ? 's' : ''}
            </p>
          )}
        </div>
        </>}
      </div>
    </div>
  )
}

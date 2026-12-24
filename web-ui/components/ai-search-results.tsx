'use client'

import { useState } from 'react'
import { Check, Star } from 'lucide-react'
import { suggestCollection, type Recommendation } from '@/lib/search/discovery'
import { useContentSearch } from '@/hooks/use-content-search'
import { SuggestedCollection } from '@/components/suggested-collection'
import { SearchResultCard } from '@/components/search-result-card'
import { UnifiedPluginCard } from '@/components/unified-plugin-card'
import type { PluginType } from '@/lib/plugin-types'
import { ThemeCard } from '@/components/theme-card'
import { themes } from '@/lib/themes'
import type { ContentType } from '@/lib/content-types'
import type { SearchFilters } from '@/lib/search/search-params'

const themesBySlug = new Map(themes.map(theme => [theme.slug, theme]))

function recommendationCard(recommendation: Recommendation) {
  const { item, reasons, requirements, partial } = recommendation
  const details = <div className="mb-4 mt-3 space-y-2 border-t border-border pt-3 text-xs text-muted-foreground">
    {reasons.slice(0, 2).map(reason => <p key={reason} className="flex items-start gap-2"><Check aria-hidden="true" className="mt-0.5 size-3 shrink-0 text-primary" /><span>{reason}</span></p>)}
    {partial && <p>Check setup and compatibility in the source.</p>}
    {item.stars > 0 && <p className="flex items-center gap-1"><Star aria-hidden="true" className="size-3" />{item.stars.toLocaleString()} repository stars</p>}
    {requirements.length > 0 && <p>Setup · {requirements.join(' · ')}</p>}
  </div>
  const theme = item.type === 'theme' ? themesBySlug.get(item.slug) : undefined
  if (theme) return <ThemeCard key={item.objectID} theme={theme}>{details}</ThemeCard>
  if (['plugin', 'skill', 'subagent', 'command', 'hook'].includes(item.type)) {
    return <UnifiedPluginCard showType key={item.objectID} plugin={{
      type: item.type as PluginType, name: item.name, slug: item.slug,
      description: item.description, category: item.category || 'uncategorized', tags: item.tags,
      marketplaceId: item.marketplaceId, marketplaceName: item.marketplace,
      repository: item.sourceUrl || (item.url.startsWith('http') ? item.url : undefined),
      detailUrl: item.url, stars: item.stars, installs: item.installs, installCommand: item.installCommand,
    }}>{details}</UnifiedPluginCard>
  }
  return <SearchResultCard key={item.objectID} hit={item}>{details}</SearchResultCard>
}

export function AiSearchResults({ query, type = 'all', filters = {} }: {
  query: string
  type?: ContentType | 'all'
  filters?: Omit<SearchFilters, 'type' | 'types'>
}) {
  const [page, setPage] = useState({ key: '', count: 9 })
  const key = JSON.stringify([query, type, filters])
  const count = page.key === key ? page.count : 9
  const result = useContentSearch(query, { type, filters, mode: 'question', limit: 60 })
  const suggested = suggestCollection(query, result.recommendations)
  const collection = suggested && type === 'theme' ? { ...suggested, title: 'Suggested themes' } : suggested
  const members = collection?.members.map(member => member.recommendation) || result.recommendations
  const remaining = collection ? result.recommendations.filter(row => !members.some(member => member.item.objectID === row.item.objectID)) : []
  const visible = Math.max(0, count - members.length)
  const gridClass = 'grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3'
  return <section aria-label="AI search results" aria-busy={result.loading} data-ready={!result.loading && result.recommendations.length > 0} className="mt-6">
    <div role="status" className="mb-6 text-sm text-muted-foreground">
      {query.trim().length < 2 ? 'Describe what you need to find relevant resources.' :
        result.loading ? 'Finding relevant resources…' :
        result.errored ? <>Search could not load. <button type="button" onClick={result.retry} className="underline underline-offset-4">Try again</button></> :
        result.recommendations.length ? `${result.recommendations.length} recommendation${result.recommendations.length === 1 ? '' : 's'} for “${query.trim()}”` :
        'No matching resources. Try another question or adjust your filters.'}
    </div>
    {collection && <div className="mb-5"><SuggestedCollection key={query + JSON.stringify(filters)} collection={collection} summaryOnly /></div>}
    <div className={gridClass}>{members.slice(0, count).map(recommendationCard)}</div>
    {remaining.length > 0 && <>
      <h2 className="mb-4 mt-8 text-xl font-medium">More matches</h2>
      <div className={gridClass}>{remaining.slice(0, visible).map(recommendationCard)}</div>
    </>}
    {result.recommendations.length > count && <button type="button"
      className="mx-auto mt-8 block rounded-lg border border-border bg-card px-5 py-2.5 text-sm transition-colors hover:bg-secondary focus-visible:ring-2 focus-visible:ring-primary"
      onClick={() => setPage({ key, count: count + 9 })}>
      Show {Math.min(9, result.recommendations.length - count)} more
    </button>}
  </section>
}

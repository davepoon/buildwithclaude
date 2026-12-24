import { useEffect, useState } from 'react'
import type { SearchFilters } from '@/lib/search/search-params'
import type { ContentType, SearchHit } from '@/lib/content-types'
import type { SearchMode } from '@/components/search-ai-mode'
import type { Recommendation } from '@/lib/search/discovery'

interface ContentSearchState {
  hits: SearchHit[]
  recommendations: Recommendation[]
  facets: Record<string, number>
  errored: boolean
}

const empty: ContentSearchState = { hits: [], recommendations: [], facets: {}, errored: false }

export function useContentSearch(query: string, { enabled = true, limit = 24, type = 'all', mode = 'keywords', filters = {} }: {
  filters?: Omit<SearchFilters, 'type' | 'types'>; mode?: SearchMode; enabled?: boolean; limit?: number; type?: ContentType | 'all'
} = {}) {
  const [revision, setRevision] = useState(0)
  const trimmed = query.trim()
  const question = mode === 'question'
  const filterKey = JSON.stringify(filters)
  const key = JSON.stringify([trimmed, type, limit, mode, filterKey, revision])
  const [result, setResult] = useState<{ key: string; state: ContentSearchState } | null>(null)

  useEffect(() => {
    if (!enabled || !trimmed || (question && trimmed.length < 2)) { setResult(null); return }
    const selected = JSON.parse(filterKey) as Record<string, string>
    const filterParams = Object.fromEntries(Object.entries(selected).filter(([, value]) => Boolean(value) && value !== 'all').map(([key, value]) => [key === 'sourceRegistry' ? 'source' : key, value]))
    const ac = new AbortController()
    const timer = setTimeout(async () => {
      try {
        const response = question
          ? await fetch('/api/discover', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ query: trimmed, type, limit: Math.min(limit, 60), ...selected }), signal: ac.signal })
          : await fetch('/api/search?' + new URLSearchParams({ ...filterParams, q: trimmed, mode: 'keywords', type, limit: String(limit) }), { signal: ac.signal })
        if (!response.ok) throw new Error('Search unavailable')
        const data = await response.json()
        const recommendations: Recommendation[] = data.recommendations ?? []
        if (!ac.signal.aborted) setResult({ key, state: {
          hits: question ? recommendations.map(r => r.item) : data.hits,
          recommendations, facets: data.facetDistribution?.type ?? {}, errored: false,
        } })
      } catch {
        if (!ac.signal.aborted) setResult({ key, state: { ...empty, errored: true } })
      }
    }, 250)
    return () => { clearTimeout(timer); ac.abort() }
  }, [enabled, trimmed, question, key, type, limit, filterKey])

  return { ...(enabled && result?.key === key ? result.state : empty), trimmed, question, retry: () => setRevision(value => value + 1),
    loading: Boolean(enabled && trimmed.length >= (question ? 2 : 1) && result?.key !== key) }
}

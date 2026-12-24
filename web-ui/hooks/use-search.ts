'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useRouter } from 'next/navigation'
import { useDebounce } from './use-debounce'

export interface UseSearchOptions<T> {
  endpoint: string
  query: string
  params?: Record<string, string | undefined>
  resultsKey?: string
  pageSize?: number
  initialItems?: T[]
  initialHasMore?: boolean
  debounceMs?: number
  urlSync?: { path: string }
  fetchOnMount?: boolean
  enabled?: boolean
}
export interface UseSearchResult<T> {
  items: T[]
  hasMore: boolean
  loading: boolean
  error: boolean
  total: number
  facets: Record<string, Record<string, number>>
  retrieval?: string
  loadMore: () => void
  retry: () => void
  loadMoreRef: React.RefObject<HTMLDivElement | null>
}

/** One abortable, paginated search lifecycle. Both reset and pagination share
 * the request identity so an old page cannot append to a new query. */
export function useSearch<T = unknown>(opts: UseSearchOptions<T>): UseSearchResult<T> {
  const { endpoint, query, params, resultsKey = 'hits', pageSize = 24, initialItems, initialHasMore = false, debounceMs = 300, urlSync, fetchOnMount, enabled = true } = opts
  const router = useRouter()
  const [items, setItems] = useState<T[]>(initialItems ?? [])
  const [hasMore, setHasMore] = useState(initialHasMore)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(false)
  const [total, setTotal] = useState(initialItems?.length ?? 0)
  const [facets, setFacets] = useState<Record<string, Record<string, number>>>({})
  const [retrieval, setRetrieval] = useState<string>()
  const [revision, setRevision] = useState(0)
  const debouncedQuery = useDebounce(query, debounceMs)
  const paramsKey = JSON.stringify(params ?? {})
  const stableParams = useMemo(() => JSON.parse(paramsKey) as Record<string, string | undefined>, [paramsKey])
  const loadMoreRef = useRef<HTMLDivElement>(null)
  const offsetRef = useRef(initialItems?.length ?? 0)
  const first = useRef(true)
  const generation = useRef(0)
  const pending = useRef<AbortController | null>(null)
  const fetching = useRef(false)
  const syncPath = urlSync?.path

  const buildQuery = useCallback((offset: number) => {
    const sp = new URLSearchParams({ limit: String(pageSize), offset: String(offset) })
    if (debouncedQuery) sp.set('q', debouncedQuery)
    for (const [key, value] of Object.entries(stableParams)) if (value) sp.set(key, value)
    return sp.toString()
  }, [pageSize, debouncedQuery, stableParams])

  const fetchPage = useCallback(async (offset: number, reset: boolean, id: number) => {
    const ac = new AbortController()
    pending.current = ac
    fetching.current = true
    setLoading(true)
    setError(false)
    try {
      const response = await fetch(`${endpoint}?${buildQuery(offset)}`, { signal: ac.signal })
      if (!response.ok) throw new Error('Search request failed')
      const data = await response.json()
      if (id !== generation.current) return
      const list = (data[resultsKey] ?? []) as T[]
      setItems((previous) => reset ? list : [...previous, ...list])
      setHasMore(Boolean(data.hasMore))
      setTotal(data.totalHits ?? data.total ?? list.length)
      setFacets(data.facetDistribution ?? {})
      setRetrieval(data.retrieval)
      offsetRef.current = offset + list.length
    } catch (err) {
      if (!ac.signal.aborted && id === generation.current) {
        setError(true)
        setHasMore(false)
        if (reset) { setItems([]); setFacets({}); setTotal(0) }
      }
    } finally {
      if (id === generation.current) { fetching.current = false; setLoading(false) }
    }
  }, [endpoint, buildQuery, resultsKey])

  useEffect(() => {
    const id = ++generation.current
    pending.current?.abort()
    fetching.current = false
    if (!enabled) { setItems([]); setFacets({}); setTotal(0); setHasMore(false); setLoading(false); setError(false); return }
    if (syncPath) {
      const sp = new URLSearchParams(stableParams as Record<string, string>)
      for (const [key, value] of Object.entries(stableParams)) if (!value) sp.delete(key)
      sp.delete('typeFacets')
      if (debouncedQuery) sp.set('q', debouncedQuery)
      router.replace(sp.size ? `${syncPath}?${sp}` : syncPath, { scroll: false })
    }
    if (first.current) {
      first.current = false
      if (!(fetchOnMount ?? !initialItems?.length)) return
    }
    setItems([])
    setFacets({})
    offsetRef.current = 0
    void fetchPage(0, true, id)
    return () => { pending.current?.abort() }
  }, [enabled, debouncedQuery, stableParams, revision, fetchPage, syncPath, router, fetchOnMount, initialItems?.length])

  const loadMore = useCallback(() => {
    if (!enabled || fetching.current || !hasMore) return
    void fetchPage(offsetRef.current, false, generation.current)
  }, [enabled, hasMore, fetchPage])
  useEffect(() => {
    const element = loadMoreRef.current
    if (!element) return
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) loadMore()
    }, { rootMargin: '100px' })
    observer.observe(element)
    return () => observer.disconnect()
  }, [loadMore])
  return { items, hasMore, loading, error, total, facets, retrieval, loadMore, loadMoreRef, retry: () => setRevision((r) => r + 1) }
}

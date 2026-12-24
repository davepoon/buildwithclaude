'use client'

import { createContext, useContext, useRef, useState, type ReactNode, type RefObject } from 'react'
import type { ContentType } from '@/lib/content-types'
import type { SearchFilters } from '@/lib/search/search-params'
import { AiSearchResults } from '@/components/ai-search-results'
import type { SearchMode } from '@/components/search-ai-mode'

interface CatalogSearchState {
  query: string
  type: ContentType
  filters: Omit<SearchFilters, 'type' | 'types'>
  mode: SearchMode
  setMode: (mode: SearchMode) => void
  inputRef: RefObject<HTMLInputElement | null>
}
const CatalogSearchContext = createContext<CatalogSearchState | null>(null)
export const useCatalogSearch = () => useContext(CatalogSearchContext)

export function CatalogSearchProvider({ children, query, type, filters = {} }: {
  children: ReactNode
  query: string
  type: ContentType
  filters?: Omit<SearchFilters, 'type' | 'types'>
}) {
  const [mode, setMode] = useState<SearchMode>('keywords')
  const inputRef = useRef<HTMLInputElement>(null)
  return <CatalogSearchContext.Provider value={{ query, type, filters, mode, setMode, inputRef }}>{children}</CatalogSearchContext.Provider>
}


export function CatalogSearchResults({ children }: { children: ReactNode }) {
  const context = useCatalogSearch()!
  return context.mode === 'question'
    ? <AiSearchResults query={context.query} type={context.type} filters={context.filters} />
    : <>{children}</>
}

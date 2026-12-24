'use client'

import { useEffect, useRef, useState, type RefObject } from 'react'
import { useRouter } from 'next/navigation'
import { Command as CommandPrimitive } from 'cmdk'
import { ArrowUp, Search, X } from 'lucide-react'
import { CatalogDiscovery } from '@/components/catalog-discovery'
import { CommandList } from '@/components/ui/command'
import { SearchAiMode, type SearchMode } from '@/components/search-ai-mode'
import { useContentSearch } from '@/hooks/use-content-search'
import { SearchResults, SEARCH_GROUP_HEADING_CLASS } from '@/components/search-results'
import { cn } from '@/lib/utils'

/**
 * The homepage hero's primary action: a prominent search field that shows the
 * same live, grouped autocomplete dropdown as the ⌘K palette (they share
 * `useContentSearch` + `SearchResults`). Picking a result navigates to it;
 * AI submissions can reveal results in the surrounding homepage. Keyword
 * selections and the see-all footer open the full /search results page.
 * The global ⌘K palette is still available via the nav (hinted by the chip).
 */
const PLACEHOLDER = 'Search names or keywords…'
const EXAMPLES = ['postgres MCP server', 'code review subagent', 'git commit command', 'dark terminal theme', 'notification hooks']

/** Types example queries into the placeholder, one after another. Static under reduced motion. */
function useTypedPlaceholder(paused: boolean) {
  const [text, setText] = useState(PLACEHOLDER)
  useEffect(() => {
    if (paused || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setText(PLACEHOLDER)
      return
    }
    let word = 0
    let len = 0
    let timer: ReturnType<typeof setTimeout>
    const tick = () => {
      const example = EXAMPLES[word]
      len += 1
      if (len > example.length) {
        // Hold the finished query, then start the next one
        word = (word + 1) % EXAMPLES.length
        len = 0
        timer = setTimeout(tick, 1800)
        return
      }
      setText(`Try “${example.slice(0, len)}”`)
      timer = setTimeout(tick, 55)
    }
    timer = setTimeout(tick, 2200)
    return () => clearTimeout(timer)
  }, [paused])
  return text
}

export function HeroSearch({ onAiSearch, onAiReset, inputRef: externalInputRef }: {
  onAiSearch?: (query: string) => void
  onAiReset?: () => void
  inputRef?: RefObject<HTMLInputElement | null>
} = {}) {
  const router = useRouter()
  const [mode, setMode] = useState<SearchMode>('keywords')
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState(false)
  const ownInputRef = useRef<HTMLInputElement>(null)
  const inputRef = externalInputRef ?? ownInputRef
  const rootRef = useRef<HTMLDivElement>(null)
  const { hits, recommendations, facets, loading, errored, trimmed, question } = useContentSearch(query, { enabled: open && mode === 'keywords', mode })

  // Close the dropdown on outside click.
  useEffect(() => {
    if (!open) return
    const onPointerDown = (e: PointerEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('pointerdown', onPointerDown)
    return () => document.removeEventListener('pointerdown', onPointerDown)
  }, [open])

  const go = (url: string) => {
    setOpen(false)
    if (url.startsWith('http')) window.open(url, '_blank')
    else router.push(url)
  }

  const submitQuestion = (text = query) => {
    const next = text.trim()
    if (next.length < 2) return
    setOpen(false)
    if (onAiSearch) onAiSearch(next)
    else go('/search?mode=question&q=' + encodeURIComponent(next))
  }

  const showDropdown = mode === 'keywords' && open && Boolean(trimmed)
  const [focused, setFocused] = useState(false)
  const placeholder = useTypedPlaceholder(focused || query.length > 0)

  return (
    <CommandPrimitive
      ref={rootRef}
      shouldFilter={false}
      label="Search the catalog"
      className={cn('relative', SEARCH_GROUP_HEADING_CLASS)}
      onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false) }}
      onKeyDownCapture={(e) => {
        // Let native buttons activate without cmdk consuming their Enter key.
        if (e.key === 'Enter' && e.target instanceof HTMLButtonElement) e.stopPropagation()
      }}
      onKeyDown={(e) => {
        if (mode === 'question' && e.key === 'Enter' && e.target === inputRef.current && !e.nativeEvent.isComposing) {
          e.preventDefault()
          e.stopPropagation()
          submitQuestion()
        }
        if (e.key === 'Escape') setOpen(false)
      }}
    >
      <div className="relative">
        <Search className="pointer-events-none absolute left-4 top-1/2 h-5 w-5 -translate-y-1/2 text-muted-foreground" />
        <CommandPrimitive.Input
          ref={inputRef}
          maxLength={500}
          value={query}
          onValueChange={(v) => {
            setQuery(v)
            if (!v.trim()) onAiReset?.()
            setOpen(true)
          }}
          onFocus={() => {
            setOpen(true)
            setFocused(true)
          }}
          onBlur={() => setFocused(false)}
          placeholder={mode === 'question' ? 'Ask a question…' : placeholder}
          aria-label="Search the catalog"
          className={cn('h-14 w-full scroll-mt-24 rounded-2xl border border-border bg-card pl-12 text-base shadow-[0_12px_40px_-12px_rgb(0_0_0/0.8)] text-foreground outline-none transition-colors placeholder:text-muted-foreground focus:border-primary/60 focus:ring-2 focus:ring-primary/20', mode === 'question' && query ? 'pr-48' : 'pr-40')}
        />
        <div className="absolute right-3 top-1/2 flex -translate-y-1/2 items-center gap-2">
          {query && <button type="button" onClick={() => {
            setQuery('')
            onAiReset?.()
            inputRef.current?.focus()
          }} aria-label="Clear search" title="Clear search" className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground focus-visible:ring-2 focus-visible:ring-primary">
            <X aria-hidden="true" className="h-4 w-4" />
          </button>}
          <SearchAiMode mode={mode} onChange={value => {
            setMode(value)
            if (value === 'keywords') onAiReset?.()
            inputRef.current?.focus()
            setOpen(true)
          }} />
          {mode === 'question' && query ? <button type="button" aria-label="Find recommendations" disabled={query.trim().length < 2}
            onClick={() => submitQuestion()}
            aria-controls="homepage-ai-results"
            className="flex size-8 items-center justify-center rounded-full bg-primary text-primary-foreground disabled:opacity-50 focus-visible:ring-2 focus-visible:ring-primary"><ArrowUp size={16} /></button> : null}
        </div>
      </div>

      {!trimmed && <CatalogDiscovery onSelect={(value) => {
        setMode('question')
        setQuery(value)
        submitQuestion(value)
      }} />}

      {showDropdown && (
        <div className="absolute left-0 right-0 top-full z-50 mt-2 overflow-hidden rounded-xl border border-border bg-popover text-popover-foreground shadow-xl">
          <CommandList className="max-h-[min(60vh,24rem)]">
            <SearchResults
              hits={hits}
              recommendations={recommendations}
              facets={facets}
              loading={loading}
              errored={errored}
              trimmed={trimmed}
              question={question}
              onQuestion={text => { setMode('question'); setQuery(text) }}
              onSelectHit={hit => go('/search?' + new URLSearchParams({
                mode: 'keywords', q: hit.name, type: hit.type,
              }))}
              onSelect={go}
            />
          </CommandList>
        </div>
      )}
    </CommandPrimitive>
  )
}

'use client'

import { ArrowUp } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useRouter } from 'next/navigation'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { Command, CommandInput, CommandList } from '@/components/ui/command'
import { SearchAiMode, type SearchMode } from '@/components/search-ai-mode'
import { useContentSearch } from '@/hooks/use-content-search'
import { SearchResults, SEARCH_GROUP_HEADING_CLASS } from '@/components/search-results'

export function GlobalSearch({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const router = useRouter()
  const inputRef = useRef<HTMLInputElement>(null)
  const [mode, setMode] = useState<SearchMode>('keywords')
  const [query, setQuery] = useState('')
  const { hits, recommendations, facets, loading, errored, trimmed, question } = useContentSearch(query, { enabled: open && mode === 'keywords', mode })

  // Clear the query when the palette closes so it opens fresh next time.
  useEffect(() => {
    if (!open) setQuery('')
  }, [open])

  const go = (url: string) => {
    onOpenChange(false)
    if (url.startsWith('http')) window.open(url, '_blank')
    else router.push(url)
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="overflow-hidden p-0" style={{ maxWidth: '36rem' }}>
        <DialogTitle className="sr-only">Search Build with Claude</DialogTitle>
        <Command shouldFilter={false} className={SEARCH_GROUP_HEADING_CLASS} onKeyDown={event => {
          if (mode === 'question' && event.key === 'Enter' && query.trim() && !event.nativeEvent.isComposing) {
            event.preventDefault()
            event.stopPropagation()
            if (query.trim().length >= 2) go('/search?mode=question&q=' + encodeURIComponent(query.trim()))
          }
        }}>
          <div className="relative">
          <CommandInput
            ref={inputRef}
            className="pr-40"
            maxLength={500}
            value={query}
            onValueChange={setQuery}
            placeholder={mode === 'keywords' ? 'Search names or keywords…' : 'Ask a question…'}
          />
          <div className="absolute right-10 top-1/2 flex -translate-y-1/2 items-center gap-1"><SearchAiMode mode={mode} onChange={value => { setMode(value); inputRef.current?.focus() }} />
            {mode === 'question' && query && <button type="button" aria-label="Find recommendations" disabled={query.trim().length < 2} className="flex size-8 items-center justify-center rounded-full bg-primary text-primary-foreground disabled:opacity-50" onClick={() => go('/search?mode=question&q=' + encodeURIComponent(query.trim()))}><ArrowUp size={16} /></button>}
          </div>
          </div>
          {(mode === 'keywords' || !query.trim()) && <CommandList className="max-h-[60vh]">
            <SearchResults
              hits={hits}
              recommendations={recommendations}
              facets={facets}
              loading={loading}
              errored={errored}
              trimmed={trimmed}
              question={question}
              onQuestion={text => go('/search?mode=question&q=' + encodeURIComponent(text))}
              onSelectHit={hit => go('/search?' + new URLSearchParams({
                mode: 'keywords', q: hit.name, type: hit.type,
              }))}
              onSelect={go}
              showBrowseLinks
            />
          </CommandList>}
        </Command>
      </DialogContent>
    </Dialog>
  )
}

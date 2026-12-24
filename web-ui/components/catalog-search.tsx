'use client'

import { useEffect, useRef, useState } from 'react'
import { useCatalogSearch } from '@/components/catalog-search-context'
export { CatalogSearchProvider, CatalogSearchResults } from '@/components/catalog-search-context'
import { Command as CommandPrimitive } from 'cmdk'
import { Search, X } from 'lucide-react'
import { SearchAiMode } from '@/components/search-ai-mode'
import { Input } from '@/components/ui/input'
import { CommandList } from '@/components/ui/command'
import { SearchResults, SEARCH_GROUP_HEADING_CLASS } from '@/components/search-results'
import { useContentSearch } from '@/hooks/use-content-search'

export function CatalogSearchField({ value, onValueChange, placeholder, 'aria-label': label }: {
  value: string
  onValueChange: (value: string) => void
  placeholder: string
  'aria-label': string
}) {
  const context = useCatalogSearch()!
  const { mode, setMode, inputRef, type, filters } = context
  const previousMode = useRef(mode)
  useEffect(() => {
    if (previousMode.current !== mode) inputRef.current?.focus()
    previousMode.current = mode
  }, [mode, inputRef])
  const root = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useState(false)
  const result = useContentSearch(value, { enabled: open && mode === 'keywords', type, mode, filters })
  useEffect(() => {
    if (!open) return
    const close = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false)
    }
    document.addEventListener('pointerdown', close)
    return () => document.removeEventListener('pointerdown', close)
  }, [open])
  return <CommandPrimitive ref={root} shouldFilter={false} label={label} className={'relative ' + SEARCH_GROUP_HEADING_CLASS}
    onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false) }}
    onKeyDown={event => { if (event.key === 'Escape') setOpen(false) }}>
    <div className="relative">
      <Search aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
      {mode === 'question' ? (
      <Input ref={inputRef} value={value} maxLength={500}
        onChange={event => onValueChange(event.target.value)}
        onFocus={() => setOpen(true)} aria-label={label}
        placeholder="Ask what you need…"
        className="h-11 w-full rounded-xl border border-border bg-card pl-10 pr-40 text-sm outline-none placeholder:text-muted-foreground focus:border-primary/60 focus:ring-2 focus:ring-primary/20" />
      ) : (
      <CommandPrimitive.Input ref={inputRef} value={value} maxLength={500}
        onValueChange={next => { onValueChange(next); setOpen(true) }}
        onFocus={() => setOpen(true)} aria-label={label}
        placeholder={placeholder}
        className="h-11 w-full rounded-xl border border-border bg-card pl-10 pr-40 text-sm outline-none placeholder:text-muted-foreground focus:border-primary/60 focus:ring-2 focus:ring-primary/20" />
      )}
      <div className="absolute right-2 top-1/2 flex -translate-y-1/2 items-center gap-1">
        <SearchAiMode mode={mode} onChange={next => { setMode(next); inputRef.current?.focus() }} />
        {value && <button type="button" aria-label="Clear search" className="flex size-8 items-center justify-center rounded-full text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-primary" onClick={() => { onValueChange(''); inputRef.current?.focus() }}><X size={14} /></button>}
      </div>
    </div>
    {mode === 'keywords' && open && result.trimmed && <div className="absolute inset-x-0 top-full z-50 mt-2 overflow-hidden rounded-xl border border-border bg-popover shadow-xl">
      <CommandList className="max-h-[min(60vh,28rem)]">
        <SearchResults {...result} onQuestion={text => { setMode('question'); onValueChange(text) }}
          onSelectHit={hit => {
            onValueChange(hit.name)
            setOpen(false)
          }}
          onSelect={() => setOpen(false)} />
      </CommandList>
    </div>}
  </CommandPrimitive>
}

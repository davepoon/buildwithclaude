'use client'

import { Sparkles } from 'lucide-react'

export type SearchMode = 'keywords' | 'question'

export function SearchAiMode({ mode, onChange }: { mode: SearchMode; onChange: (mode: SearchMode) => void }) {
  const active = mode === 'question'
  return (
    <button type="button" aria-label="AI mode" aria-pressed={active}
      title={active ? 'AI mode is on. Click to return to keyword search.' : 'Ask a question to find relevant tools.'}
      onKeyDown={event => { if (event.key === 'Enter' || event.key === ' ') event.stopPropagation() }}
      onClick={() => onChange(active ? 'keywords' : 'question')}
      className="inline-flex h-8 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border border-border bg-transparent px-2.5 text-xs font-medium text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary aria-pressed:border-primary/40 aria-pressed:bg-primary/15 aria-pressed:text-foreground"
    >
      <Sparkles aria-hidden="true" className="h-3.5 w-3.5" /> AI mode
    </button>
  )
}

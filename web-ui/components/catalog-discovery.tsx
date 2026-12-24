'use client'

import { useCatalogSearch } from '@/components/catalog-search-context'
import type { ContentType } from '@/lib/content-types'

const DESIGN_QUESTIONS = [
  'How can I design a polished frontend?',
  'How can I design a native iOS app?',
  'How can I design a game?',
]

export const SEARCH_QUESTIONS = [
  ...DESIGN_QUESTIONS,
  'How can I test my app with Playwright?',
  'What can review my code?',
  'How can I make my Next.js app accessible?',
]

const catalogQuestions: Record<ContentType, string[]> = {
  plugin: [...DESIGN_QUESTIONS, 'What can review my code?'],
  skill: [...DESIGN_QUESTIONS, 'How can I test my app with Playwright?', 'What can extract text from a PDF?'],
  command: ['How can I review my changes?', 'What can help me write a commit message?'],
  hook: ['How can I format files after editing?', 'What can notify me when Claude finishes?'],
  'mcp-server': ['How can I query PostgreSQL?', 'What can connect Claude to GitHub?'],
  marketplace: ['Where can I find design plugins?', 'Where can I find testing tools?'],
  theme: ['What dark themes can I try?', 'Which themes use pastel colors?'],
  subagent: ['What can review my code?', 'How can I audit accessibility?'],
}

export function CatalogDiscovery({ type, onSelect }: { type?: ContentType; onSelect: (query: string) => void }) {
  const search = useCatalogSearch()
  return (
    <div role="group" aria-label="Suggested questions" className={`my-4 flex flex-wrap gap-2 ${type ? '' : 'justify-center'}`}>
      {(type ? catalogQuestions[type] : SEARCH_QUESTIONS).map(question => (
        <button type="button" key={question} onClick={() => {
          search?.setMode('question')
          onSelect(question)
          search?.inputRef.current?.focus()
        }}
          className="rounded-full border border-border bg-card px-3 py-1.5 text-left text-sm text-muted-foreground transition-colors hover:border-primary/50 hover:text-foreground focus-visible:ring-2 focus-visible:ring-primary">
          {question}
        </button>
      ))}
    </div>
  )
}

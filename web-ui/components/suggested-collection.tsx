'use client'

import { useState } from 'react'
import { ArrowUpRight, Check, Copy, Layers } from 'lucide-react'
import Link from 'next/link'
import { CommandGroup, CommandItem } from '@/components/ui/command'
import { TYPE_LABELS, getTypeBadgeClasses } from '@/lib/content-types'
import type { suggestCollection } from '@/lib/search/discovery'

type Collection = NonNullable<ReturnType<typeof suggestCollection>>
const rowClass = 'group flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left transition-colors hover:bg-secondary focus-visible:outline-primary data-[selected=true]:bg-secondary'

export function SuggestedCollection({ collection, onSelect, summaryOnly = false }: { collection: Collection; onSelect?: (url: string) => void; summaryOnly?: boolean }) {
  const [copyState, setCopyState] = useState<'idle' | 'copied' | 'error'>('idle')
  const { title, members } = collection
  async function copy() {
    try {
      const lines = members.map(({ recommendation: { item }, role }) =>
        [role || TYPE_LABELS[item.type], item.name, new URL(item.url, window.location.origin).href].join(' · '))
      await navigator.clipboard.writeText([title, ...lines].join('\n'))
      setCopyState('copied')
    } catch { setCopyState('error') }
  }
  const copyLabel = copyState === 'copied' ? 'Collection links copied' : copyState === 'error' ? 'Retry copying' : 'Copy collection links'
  const rows = members.map(({ recommendation: { item }, role }) => {
    const content = <>
      <span className={`shrink-0 rounded px-1.5 py-1 text-[10px] font-medium ${getTypeBadgeClasses(item.type)}`}>{TYPE_LABELS[item.type]}</span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-medium">{item.name}</span>
        <span className="block truncate text-xs text-muted-foreground">{[role, item.marketplace, item.description].filter(Boolean).join(' · ')}</span>
      </span>
      <ArrowUpRight aria-hidden="true" className="h-4 w-4 shrink-0 text-muted-foreground group-hover:text-primary" />
    </>
    return onSelect
      ? <CommandItem key={item.objectID} value={item.objectID} onSelect={() => onSelect(item.url)} className={rowClass}>{content}</CommandItem>
      : <Link key={item.objectID} href={item.url} className={rowClass}>{content}</Link>
  })
  const action = <>{copyState === 'copied' ? <Check size={14} /> : <Copy size={14} />}{copyLabel}</>
  const actionClass = 'inline-flex items-center gap-2 rounded-md px-3 py-2 text-xs text-muted-foreground hover:text-foreground data-[selected=true]:bg-secondary'
  return <section aria-label="Suggested collection" className="m-2 overflow-hidden rounded-xl border border-border bg-card">
    <div className="flex flex-wrap items-center gap-3 px-3 py-3">
      <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary"><Layers size={18} aria-hidden="true" /></span>
      <div className="min-w-0 flex-1"><p className="text-xs text-muted-foreground">Suggested collection · {members.length} resources</p><p className="line-clamp-2 break-words text-base font-medium">{title}</p></div>
      {summaryOnly && <button type="button" onClick={copy} className={actionClass}>{action}</button>}
    </div>
    {!summaryOnly && (onSelect ? <CommandGroup aria-label={title}>{rows}<CommandItem value="__copy_collection__" onSelect={copy} className={actionClass}>{action}</CommandItem></CommandGroup>
      : <div className="p-1">{rows}<button type="button" onClick={copy} className={actionClass}>{action}</button></div>)}
    <span role="status" className="sr-only">{copyState === 'copied' ? 'Collection links copied' : copyState === 'error' ? 'Copy failed. Try again.' : ''}</span>
  </section>
}

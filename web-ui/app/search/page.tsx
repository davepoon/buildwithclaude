import { Suspense } from 'react'
import type { Metadata } from 'next'
import SearchClient from './search-client'
import { isSearchContentType } from '@/lib/search/search-types'
import { interpretTask } from '@/lib/search/discovery'
import { redirect } from 'next/navigation'

export const dynamic = 'force-dynamic'

export const metadata: Metadata = {
  title: 'Search | Build with Claude',
  description:
    'Search across plugins, skills, subagents, commands, hooks, MCP servers, marketplaces, and themes.',
}

export default async function SearchPage({
  searchParams,
}: {
  searchParams: Promise<{ q?: string; type?: string; mode?: string; technology?: string }>
}) {
  const params = await searchParams
  const initialQuery = typeof params.q === 'string' ? params.q : ''
  const type = params.type && isSearchContentType(params.type) ? params.type : 'all'
  if (!initialQuery && params.mode === 'discover') redirect(type === 'all' ? '/' : `/${type}s`)

  return (
    <Suspense fallback={null}>
      <SearchClient initialQuery={initialQuery} initialType={type} initialMode={params.mode === 'keywords' ? 'keywords' : params.mode === 'question' || interpretTask(initialQuery).descriptive ? 'question' : 'keywords'} />
    </Suspense>
  )
}
